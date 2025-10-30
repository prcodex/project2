# XSCRAPER Technical Architecture

## 🏛️ System Architecture

### High-Level Overview

```
┌─────────────┐      ┌──────────────┐      ┌─────────────┐
│   Twitter   │──────│    Apify     │──────│    Cron     │
│  (35 accts) │      │   Scraper    │      │   Job       │
└─────────────┘      └──────────────┘      └──────┬──────┘
                                                    │
                                                    │ Fetch & AI
                                                    │ Enrich
                                                    ▼
                                            ┌────────────────┐
                                            │   LanceDB      │
                                            │   on S3        │
                                            └────────┬───────┘
                                                     │
                                                     │ Read
                                                     ▼
┌─────────────┐      ┌──────────────┐      ┌────────────────┐
│   Browser   │◄─────│    Flask     │◄─────│   Python       │
│   (User)    │      │  Web Server  │      │   Backend      │
└─────────────┘      └──────────────┘      └────────────────┘
```

---

## 🗄️ Database Architecture

### LanceDB Schema

**Location**: `s3://sage-unified-feed-lance/tweetss3/tweets.lance`

**Core Fields**:
```python
{
    # Tweet Identity
    "id": str,                      # Twitter tweet ID (unique)
    "created_at": timestamp,        # Tweet creation time (UTC)
    
    # Content
    "text": str,                    # Tweet text content
    "username": str,                # Author username
    "author_username": str,         # Alternative author field
    
    # AI Enrichment
    "keywords": List[str],          # Financial keywords (3-5)
    "ai_enrichment": {
        "relevance_score": int,     # 0-10 importance
        "sentiment": str,           # positive/neutral/negative
        "category": str,            # Fed/Markets/Economic/etc
        "market_impact": str,       # high/medium/low
        "reasoning": str,           # AI explanation
        "enriched_at": timestamp,   # When enriched
        "model": str               # Claude model used
    },
    
    # Major Actors (Oct 16, 2025 enhancement)
    "major_actors": {
        "people": List[str],        # Names mentioned
        "organizations": List[str], # Companies, institutions
        "tickers": List[str],       # Stock symbols
        "countries": List[str]      # Geographic mentions
    },
    
    # Metadata
    "raw_data": dict,              # Original tweet data
    "url": str,                    # Tweet URL
    "source": str                  # Data source identifier
}
```

**Indexes**:
- Primary: `id` (unique tweet identifier)
- Time-series: `created_at` (DESC for latest first)
- Vector: Embeddings for semantic search (future)

**Size**:
- Current: 13,300+ tweets
- Growth: ~50-100 tweets/day
- Storage: ~200MB (compressed on S3)

---

## 🔄 Data Pipeline

### 1. Tweet Collection (Cron Job)

**File**: `xscraper_30min_50tweets_with_ai.py`

**Schedule**: Every 15 minutes (`*/15 * * * *`)

**Process Flow**:
```python
def main():
    # 1. Connect to LanceDB
    db = lancedb.connect("s3://sage-unified-feed-lance/tweetss3")
    tweets_table = db.open_table("tweets")
    
    # 2. Load ALL existing tweet IDs (fixed Oct 30)
    existing_df = tweets_table.to_pandas()  # NOT .limit(10000)!
    existing_ids = set(existing_df['id'].tolist())
    
    # 3. Fetch latest 50 tweets from Apify
    client = ApifyClient("YOUR_APIFY_API_KEY_HERE")
    run_input = {
        "startUrls": ["https://x.com/i/lists/1955968749036572718"],
        "maxItems": 50,
        "sort": "Latest"
    }
    run = client.actor("61RPP7dywgiy0JPD0").call(run_input=run_input)
    
    # 4. Process each tweet
    new_tweets = []
    for item in client.dataset(run["defaultDatasetId"]).iterate_items():
        tweet_id = item.get("id")
        
        # Skip duplicates
        if tweet_id in existing_ids:
            continue
            
        # Enrich with AI
        enrichment = enrich_tweet_quick(item['text'], item['username'])
        
        # Add to new tweets
        new_tweets.append({
            'id': tweet_id,
            'text': item['text'],
            'created_at': parse_time(item['createdAt']),
            'username': item['username'],
            'keywords': enrichment['keywords'],
            'ai_enrichment': enrichment['ai_enrichment'],
            'major_actors': enrichment['major_actors']
        })
    
    # 5. Save to LanceDB
    if new_tweets:
        tweets_table.add(pd.DataFrame(new_tweets))
```

### 2. AI Enrichment

**Model**: Claude 3.5 Haiku (`claude-3-5-haiku-20241022`)

**Prompt Template**:
```python
prompt = f"""Analyze this financial tweet and extract JSON data.

Tweet from @{username}: {tweet_text}

Return ONLY JSON (no markdown):
{{
  "keywords": ["term1", "term2", "term3"],
  "main_actors": {{
    "people": ["Name1", "Name2"],
    "organizations": ["Org1", "Org2"],
    "tickers": ["AAPL", "TSLA"],
    "countries": ["USA", "China"]
  }},
  "ai_enrichment": {{
    "relevance_score": 5,
    "category": "Markets",
    "sentiment": "positive",
    "market_impact": "medium",
    "reasoning": "Brief explanation"
  }}
}}"""
```

**Token Usage**:
- Input: ~200 tokens (tweet + prompt)
- Output: ~150 tokens (JSON response)
- Cost: ~$0.0001 per tweet

**Error Handling**:
```python
try:
    response = anthropic_client.messages.create(
        model="claude-3-5-haiku-20241022",
        max_tokens=512,
        temperature=0.3,
        messages=[{"role": "user", "content": prompt}]
    )
    enrichment = json.loads(response.content[0].text)
except Exception as e:
    # Fallback to default values
    enrichment = {
        "keywords": [],
        "main_actors": {"people": [], "organizations": [], "tickers": [], "countries": []},
        "ai_enrichment": {
            "relevance_score": 0,
            "category": "other",
            "sentiment": "neutral",
            "market_impact": "low",
            "reasoning": f"Error: {str(e)[:50]}"
        }
    }
```

### 3. Web Application (Flask)

**File**: `xscraper_twitter.py`

**Port**: 8509

**Key Routes**:

```python
@app.route('/')
def index():
    """Main interface - loads first 50 tweets"""
    return render_template('twitter.html', 
                         initial_items=all_items[:50])

@app.route('/api/feed')
def get_feed():
    """API endpoint for auto-refresh (FIXED Oct 30)"""
    load_data()  # ← Reloads from database
    
    page = request.args.get('page', 1, type=int)
    start = (page - 1) * 50
    end = start + 50
    
    return jsonify({
        'items': all_items[start:end],
        'total': len(all_items),
        'has_more': end < len(all_items)
    })

@app.route('/api/load_more')
def load_more():
    """Pagination - load 50 more tweets"""
    offset = request.args.get('offset', 0, type=int)
    limit = request.args.get('limit', 50, type=int)
    
    items = all_items[offset:offset+limit]
    has_more = (offset + limit) < len(all_items)
    
    return jsonify({
        'items': items,
        'has_more': has_more,
        'next_offset': offset + limit
    })

@app.route('/api/rate', methods=['POST'])
def rate_item():
    """Save user rating"""
    data = request.get_json()
    tweet_id = data['id']
    rating = data['rating']
    
    user_ratings[tweet_id] = {
        'rating': rating,
        'timestamp': datetime.now().isoformat()
    }
    
    # Persist to file
    with open('user_ratings.json', 'w') as f:
        json.dump(user_ratings, f, indent=2)
    
    return jsonify({'success': True})

@app.route('/api/refresh')
def refresh_data():
    """Manual refresh endpoint"""
    load_data()
    load_user_ratings()
    return jsonify({'success': True, 'items': len(all_items)})
```

**Data Loading**:
```python
def load_data():
    """Load tweets from LanceDB"""
    global all_items
    
    # Connect to S3
    db = lancedb.connect("s3://sage-unified-feed-lance/tweetss3")
    
    # Load tweets (limit to 2000 most recent for performance)
    tweets_table = db.open_table("tweets")
    tweets = tweets_table.to_pandas() \
        .sort_values("created_at", ascending=False) \
        .head(2000)
    
    # Process and enrich for display
    all_items = []
    for _, row in tweets.iterrows():
        item = {
            'id': row['id'],
            'username': row['username'],
            'text': make_links_clickable(row['text']),
            'created_at_brazil': format_brazil_time(row['created_at']),
            'keywords': extract_keywords(row),
            'major_actors': extract_actors(row),
            'sentiment': row.get('ai_enrichment', {}).get('sentiment', 'neutral'),
            'relevance_score': row.get('ai_enrichment', {}).get('relevance_score', 0),
            'market_impact': row.get('ai_enrichment', {}).get('market_impact', 'low'),
            'user_rating': user_ratings.get(row['id'], {}).get('rating', 0)
        }
        all_items.append(item)
    
    logger.info(f"Loaded {len(all_items)} items")
```

---

## 🎨 Frontend Architecture

### HTML Template Structure

**File**: `templates/twitter.html`

**Layout**:
```html
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>XSCRAPER - Financial Intelligence</title>
    <style>
        /* Twitter-like dark theme */
        body { background: #15202B; color: #fff; }
        .tweet { background: #192734; border-radius: 12px; }
    </style>
</head>
<body>
    <!-- Header -->
    <div class="header">
        <h1>🔍 XSCRAPER</h1>
        <div class="stats">
            <span id="total">{{ initial_items|length }}</span> items
            | Update in: <span id="countdown">5:00</span>
        </div>
    </div>
    
    <!-- Feed -->
    <div id="feed">
        {% for item in initial_items %}
        <div class="tweet">
            <!-- Username + Time -->
            <div class="tweet-header">
                <strong>@{{ item.username }}</strong>
                <span class="time">{{ item.created_at_brazil }}</span>
            </div>
            
            <!-- Tweet Text -->
            <div class="tweet-text">{{ item.text|safe }}</div>
            
            <!-- Keywords -->
            <div class="keywords">
                {% for kw in item.keywords_list %}
                <span class="keyword">{{ kw }}</span>
                {% endfor %}
            </div>
            
            <!-- Major Actors -->
            {% if item.major_actors %}
            <div class="actors">
                👥 {{ item.major_actors|join(', ') }}
            </div>
            {% endif %}
            
            <!-- Sentiment + AI Score -->
            <div class="sentiment">
                {% if item.sentiment == 'positive' %}📈{% endif %}
                {% if item.sentiment == 'negative' %}📉{% endif %}
                {% if item.sentiment == 'neutral' %}➖{% endif %}
                {{ item.sentiment|title }}
                | Impact: {{ item.market_impact|upper }}
                | 🤖 AI: {{ item.relevance_score }}/10
            </div>
            
            <!-- User Rating -->
            <div class="rating">
                <span class="stars" onclick="rateItem('{{ item.id }}', this)">
                    ★★★★★★★★★★
                </span>
                <button onclick="saveRating('{{ item.id }}')">Save</button>
            </div>
        </div>
        {% endfor %}
    </div>
    
    <!-- Load More Button -->
    <button id="load-more" onclick="loadMoreTweets()">
        📥 Load 50 More Tweets
    </button>
    
    <script>
        // Auto-refresh every 5 minutes
        let updateInterval = 5 * 60 * 1000;
        let nextUpdate = Date.now() + updateInterval;
        
        function updateFeed() {
            fetch('/api/feed?t=' + Date.now())
            .then(response => response.json())
            .then(data => {
                renderUpdatedFeed(data.items);
                nextUpdate = Date.now() + updateInterval;
            });
        }
        
        function updateTimer() {
            const remaining = Math.max(0, nextUpdate - Date.now());
            const minutes = Math.floor(remaining / 60000);
            const seconds = Math.floor((remaining % 60000) / 1000);
            document.getElementById('countdown').textContent = 
                minutes + ':' + (seconds < 10 ? '0' : '') + seconds;
            
            if (remaining <= 0) {
                updateFeed();
            }
        }
        
        setInterval(updateTimer, 1000);
        setInterval(updateFeed, updateInterval);
        
        // Load more tweets
        let currentOffset = {{ initial_items|length }};
        function loadMoreTweets() {
            fetch(`/api/load_more?offset=${currentOffset}&limit=50`)
            .then(response => response.json())
            .then(data => {
                appendTweets(data.items);
                currentOffset += data.items.length;
                if (!data.has_more) {
                    document.getElementById('load-more').textContent = 
                        '✅ All tweets loaded';
                    document.getElementById('load-more').disabled = true;
                }
            });
        }
        
        // Rating system
        function rateItem(id, element) {
            const x = event.clientX - element.getBoundingClientRect().left;
            const width = element.offsetWidth;
            const rating = Math.ceil((x / width) * 10);
            element.setAttribute('data-rating', rating);
        }
        
        function saveRating(id) {
            const rating = document.querySelector(`[onclick*="${id}"]`)
                                  .getAttribute('data-rating');
            fetch('/api/rate', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id: id, rating: parseInt(rating)})
            }).then(() => {
                // Show success feedback
            });
        }
    </script>
</body>
</html>
```

### JavaScript Functions

**Link Processing**:
```javascript
function make_links_clickable(text) {
    // URLs
    text = text.replace(
        /(https?:\/\/[^\s<>"{}|\^`\[\]]+)/g,
        '<a href="$1" target="_blank">$1</a>'
    );
    
    // @mentions
    text = text.replace(
        /@(\w+)/g,
        '<a href="https://x.com/$1" target="_blank">@$1</a>'
    );
    
    // #hashtags
    text = text.replace(
        /#(\w+)/g,
        '<a href="https://x.com/hashtag/$1" target="_blank">#$1</a>'
    );
    
    return text;
}
```

---

## 🔐 Security & Authentication

### AWS Credentials

**Storage**: `~/.aws/credentials`

```ini
[default]
aws_access_key_id = YOUR_AWS_ACCESS_KEY_HERE
aws_secret_access_key = [SECRET]
region = us-west-2
```

**Usage**:
```python
# Load credentials
cred_path = os.path.expanduser("~/.aws/credentials")
config = configparser.ConfigParser()
config.read(cred_path)
aws_key = config['default']['aws_access_key_id']
aws_secret = config['default']['aws_secret_access_key']

# Use in LanceDB connection
db = lancedb.connect(
    "s3://sage-unified-feed-lance/tweetss3",
    storage_options={
        "aws_access_key_id": aws_key,
        "aws_secret_access_key": aws_secret,
        "region": "us-west-2"
    }
)
```

### API Keys

**Apify**: `YOUR_APIFY_API_KEY_HERE`  
**Anthropic**: `YOUR_ANTHROPIC_API_KEY_HERE`

**Environment Variables** (recommended):
```bash
export APIFY_API_KEY="YOUR_APIFY_API_KEY_HERE"
export ANTHROPIC_API_KEY="sk-ant-api03-..."
```

---

## 📊 Performance Characteristics

### Latency

| Operation | Time | Notes |
|-----------|------|-------|
| Apify Tweet Fetch | 10-15s | Network + scraping |
| AI Enrichment (per tweet) | 0.5-1s | Claude Haiku |
| Total Cron Run | 60-90s | 50 tweets |
| LanceDB Query | 1-2s | 2000 tweets from S3 |
| Flask Page Load | 0.5s | Cached data |
| Frontend Refresh | 2-3s | Reload from DB |

### Throughput

| Metric | Value |
|--------|-------|
| Tweets fetched/hour | 200 (4 runs × 50) |
| Tweets fetched/day | ~4,800 |
| Actual new tweets/day | 50-100 |
| Duplicate rate | 70-90% |
| Database writes/day | 96 |
| Frontend refreshes/hour | 12 |

### Resource Usage

| Resource | Usage |
|----------|-------|
| Disk (S3) | 200MB |
| Memory (Flask) | 250MB |
| CPU (Cron) | Burst to 50% for 60s |
| Network (S3) | 2GB/day transfer |
| API Calls (Apify) | 96/day |
| API Calls (Claude) | 500-1000/day |

---

## 🔄 Deployment Architecture

### AWS Infrastructure

```
Internet
    │
    ▼
┌────────────────────┐
│   Route 53 DNS     │
│   argus.data-      │
│   codex.com        │
└────────┬───────────┘
         │
         ▼
┌────────────────────┐
│   Elastic IP       │
│ 44.225.226.126     │
└────────┬───────────┘
         │
         ▼
┌────────────────────────────────────┐
│   EC2 Instance                     │
│   i-06360d2516ecd4a35               │
│                                    │
│   ┌──────────────────────────┐    │
│   │   Nginx (Port 80)        │    │
│   │   /xscraper → :8509      │    │
│   └──────────┬───────────────┘    │
│              │                     │
│              ▼                     │
│   ┌──────────────────────────┐    │
│   │   Flask (Port 8509)      │    │
│   │   xscraper_twitter.py    │    │
│   └──────────┬───────────────┘    │
│              │                     │
│              │ Read                │
│              ▼                     │
│   ┌──────────────────────────┐    │
│   │   Cron Job               │    │
│   │   */15 * * * *           │────┼──┐ Write
│   └──────────────────────────┘    │  │
└────────────────────────────────────┘  │
                                        │
                                        ▼
                              ┌─────────────────┐
                              │   AWS S3        │
                              │   LanceDB       │
                              │   us-west-2     │
                              └─────────────────┘
```

### Domain Configuration

**DNS Records**:
```
argus.data-codex.com     A    44.225.226.126   TTL 300
www.argus.data-codex.com A    44.225.226.126   TTL 300
```

**Nginx Reverse Proxy**:
```nginx
location /xscraper {
    proxy_pass http://localhost:8509;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
}
```

---

## 🔍 Monitoring & Observability

### Logging

**Cron Logs**: `/home/ubuntu/logs/xscraper_cron.log`
```
2025-10-30 07:15 AM ET
✅ Fetched: 50
✅ New: 12
🔄 Duplicates: 38
💰 Cost: $0.0212
```

**Flask Logs**: `/home/ubuntu/logs/xscraper_twitter.log`
```
INFO:__main__:Loaded 1898 items (filtered 384 retweets from 2282 total)
INFO:werkzeug:127.0.0.1 - - [30/Oct/2025 10:00:45] "GET / HTTP/1.1" 200
```

### Health Checks

```bash
# Check cron is running
crontab -l | grep xscraper

# Check Flask is running
ps aux | grep xscraper_twitter.py

# Check port is listening
netstat -tlnp | grep 8509

# Check database freshness
python3 -c "import lancedb; db = lancedb.connect('s3://sage-unified-feed-lance/tweetss3'); \
    tbl = db.open_table('tweets'); df = tbl.to_pandas(); \
    print(f'Latest: {df[\"created_at\"].max()}')"
```

### Metrics to Monitor

| Metric | Threshold | Alert |
|--------|-----------|-------|
| Latest tweet age | < 30 min | Warning if > 1 hour |
| Cron execution | Every 15 min | Alert if missed 3 runs |
| Database size | Growing | Alert if no growth for 24h |
| Flask uptime | 24/7 | Alert if down |
| Duplicate rate | 70-90% | Alert if < 50% or > 95% |
| New tweets/day | 50-100 | Alert if < 20 or > 200 |

---

## 🔧 Configuration Management

### Environment Variables

```bash
# Required
APIFY_API_KEY="YOUR_APIFY_API_KEY_HERE"
ANTHROPIC_API_KEY="sk-ant-api03-..."
AWS_ACCESS_KEY_ID="YOUR_AWS_ACCESS_KEY_HERE"
AWS_SECRET_ACCESS_KEY="..."

# Optional
FLASK_PORT=8509
FLASK_DEBUG=False
LOG_LEVEL=INFO
UPDATE_INTERVAL=900  # 15 minutes in seconds
```

### Tunable Parameters

**Cron Frequency**:
```bash
# Default: Every 15 minutes
*/15 * * * *

# Alternative: Every 30 minutes (reduce cost)
*/30 * * * *

# Alternative: Every hour (minimal updates)
0 * * * *
```

**Flask Refresh Interval**:
```javascript
// Default: 5 minutes
let updateInterval = 5 * 60 * 1000;

// Alternative: 10 minutes (reduce load)
let updateInterval = 10 * 60 * 1000;
```

**Tweet Limit**:
```python
# Default: Load 2000 most recent
tweets = tweets_table.to_pandas() \
    .sort_values("created_at", ascending=False) \
    .head(2000)

# Alternative: Load all (slower)
tweets = tweets_table.to_pandas() \
    .sort_values("created_at", ascending=False)

# Alternative: Load 1000 (faster)
tweets = tweets_table.to_pandas() \
    .sort_values("created_at", ascending=False) \
    .head(1000)
```

---

## 🚀 Future Enhancements

### Planned Features

1. **WebSocket Auto-Update**: Replace polling with push notifications
2. **Search Functionality**: Full-text search across tweets
3. **Advanced Filters**: By sentiment, relevance, actor, date range
4. **Export Capability**: CSV/JSON export of filtered tweets
5. **Analytics Dashboard**: Charts for trends, sentiment over time
6. **Multi-User Support**: User accounts and personalized feeds
7. **Alert System**: Email/SMS for high-impact tweets

### Scalability Considerations

**Current Limits**:
- Single EC2 instance
- 13,300 tweets (1 week of data)
- Manual deployment

**Future Architecture**:
- Load balancer for multiple Flask instances
- Database partitioning by date
- CI/CD pipeline
- Automated backups
- Disaster recovery

---

**Document Version**: 1.0  
**Last Updated**: October 30, 2025  
**Status**: Production Architecture

