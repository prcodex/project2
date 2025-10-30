# XSCRAPER - Real-time Financial Twitter Intelligence System (Project2)

## 🎯 Project Overview

XSCRAPER is a production-ready financial news aggregation system that monitors 35+ Twitter accounts from top financial sources, enriches tweets with AI analysis, and presents them in a beautiful Twitter-like interface with auto-refresh capabilities.

**Live System**: http://44.225.226.126:8509 or http://argus.data-codex.com/xscraper

---

## 📊 System Metrics

- **Total Tweets**: 13,300+ (growing continuously)
- **Data Sources**: 35+ curated Twitter accounts
- **AI Enrichment**: Claude 3.5 Haiku
- **Update Frequency**: Every 15 minutes
- **Interface Refresh**: Every 5 minutes
- **Cost**: ~$0.02 per fetch cycle (~$2/day, $60/month)
- **Uptime**: 24/7 automated operation

---

## 🏗️ Architecture

### Three-Tier System

```
┌─────────────────────────────────────────────────────────────┐
│                    USER BROWSER                              │
│              (Twitter-like Interface)                        │
│        Auto-refresh every 5 minutes                          │
└──────────────────┬──────────────────────────────────────────┘
                   │ HTTP
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                 FLASK APPLICATION                            │
│              (Port 8509 - Python)                            │
│     • Serves HTML/CSS/JS                                     │
│     • API endpoints (/api/feed, /api/refresh)                │
│     • Loads data from LanceDB                                │
│     • User ratings persistence                               │
└──────────────────┬──────────────────────────────────────────┘
                   │ S3 Protocol
                   ▼
┌─────────────────────────────────────────────────────────────┐
│               LANCEDB ON S3                                  │
│     s3://sage-unified-feed-lance/tweetss3                    │
│     • Vector database for tweets                             │
│     • AI enrichment metadata                                 │
│     • 13,300+ tweets indexed                                 │
└──────────────────┬──────────────────────────────────────────┘
                   │ Write every 15 min
                   ▼
┌─────────────────────────────────────────────────────────────┐
│              CRON JOB (Data Fetcher)                         │
│     xscraper_30min_50tweets_with_ai.py                       │
│     • Runs every 15 minutes                                  │
│     • Fetches 50 tweets via Apify                            │
│     • AI enrichment with Claude Haiku                        │
│     • Duplicate detection                                    │
│     • Saves to LanceDB                                       │
└──────────────────┬──────────────────────────────────────────┘
                   │ API Call
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                 APIFY TWITTER SCRAPER                        │
│     Actor: 61RPP7dywgiy0JPD0                                 │
│     • Fetches from Twitter List                              │
│     • List ID: 1955968749036572718                           │
│     • Returns 50 latest tweets                               │
│     • Cost: ~$0.01 per run                                   │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔄 Data Flow

### 1. Tweet Collection (Every 15 Minutes)

```bash
# Cron triggers at :00, :15, :30, :45
*/15 * * * * cd /home/ubuntu && python3 xscraper_30min_50tweets_with_ai.py
```

**Process:**
1. Connect to LanceDB on S3
2. Load existing tweet IDs (for duplicate detection)
3. Call Apify API to fetch 50 latest tweets
4. For each tweet:
   - Check if tweet ID already exists
   - If new: Enrich with Claude Haiku AI
   - Extract: keywords, sentiment, relevance score, market impact, major actors
5. Save new tweets to LanceDB
6. Log results

**Output Example:**
```
🚀 XSCRAPER 30-Minute Tweet Update + AI Enrichment
⏰ 2025-10-30 07:15 AM ET

✅ Fetched: 50
✅ New: 12
🤖 Enriched: 12
🔄 Duplicates: 38
💰 Cost: $0.0212
```

### 2. Web Interface (Continuous)

**Flask Application** (`xscraper_twitter.py`):
- Runs on port 8509
- Loads tweets from LanceDB at startup
- Serves HTML/CSS/JS interface
- Provides API endpoints

**Key Endpoints:**
- `GET /` - Main interface (loads first 50 tweets)
- `GET /api/feed` - Returns fresh tweets (reloads from DB)
- `GET /api/load_more` - Pagination (50 tweets per page)
- `POST /api/rate` - Save user ratings

### 3. Frontend Auto-Refresh

**JavaScript Timer** (in `twitter.html`):
```javascript
let updateInterval = 5 * 60 * 1000; // 5 minutes
setInterval(updateFeed, updateInterval);

function updateFeed() {
    fetch('/api/feed?t=' + Date.now())
    .then(response => response.json())
    .then(data => {
        renderUpdatedFeed(data.items);
        // Update UI with fresh tweets
    });
}
```

---

## 📁 File Structure

```
project2/
├── README.md                          # This file
├── ARCHITECTURE.md                     # Detailed architecture
├── SETUP.md                           # Installation guide
├── TROUBLESHOOTING.md                 # Problem solving guide
├── OCTOBER_30_FIX.md                  # Major bug fix documentation
│
├── src/
│   ├── cron/
│   │   └── xscraper_30min_50tweets_with_ai.py  # Data fetcher
│   │
│   ├── webapp/
│   │   └── xscraper_twitter.py        # Flask application
│   │
│   └── templates/
│       └── twitter.html                # UI template
│
├── docs/
│   ├── API.md                         # API documentation
│   ├── DATABASE.md                    # LanceDB schema
│   ├── DEPLOYMENT.md                  # AWS deployment
│   └── MONITORING.md                  # Health checks
│
├── config/
│   ├── crontab.txt                    # Cron configuration
│   └── nginx.conf                     # Nginx proxy config
│
└── scripts/
    ├── deploy.sh                      # Deployment script
    ├── backup.sh                      # Backup script
    └── health_check.sh                # Monitoring script
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- AWS credentials (S3 access)
- Apify API key
- Anthropic API key

### Installation

```bash
# 1. Clone repository
git clone https://github.com/prcodex/project2.git
cd project2

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env with your API keys

# 4. Test data fetch
python src/cron/xscraper_30min_50tweets_with_ai.py

# 5. Start Flask app
python src/webapp/xscraper_twitter.py

# 6. Open browser
http://localhost:8509
```

### Production Deployment

```bash
# 1. SSH to AWS server
ssh -i ~/.ssh/aws-ec2-key ubuntu@44.225.226.126

# 2. Deploy code
cd /home/ubuntu/newspaper_project
git pull

# 3. Setup cron
crontab -e
# Add: */15 * * * * cd /home/ubuntu && python3 xscraper_30min_50tweets_with_ai.py >> /home/ubuntu/logs/xscraper_cron.log 2>&1

# 4. Start Flask
cd /home/ubuntu/newspaper_project
nohup python3 xscraper_twitter.py > /home/ubuntu/logs/xscraper_twitter.log 2>&1 &

# 5. Configure Nginx (optional)
# See config/nginx.conf
```

---

## 🐛 Common Issues & Solutions

### Issue 1: Interface Shows Old Tweets

**Symptom**: Browser displays tweets from yesterday, but database has fresh tweets.

**Cause**: Browser caching old HTML.

**Solution**:
```bash
# Hard refresh browser: Ctrl+F5 (Windows) or Cmd+Shift+R (Mac)
# OR clear browser cache
# OR open in Incognito/Private window
```

### Issue 2: Duplicate Tweets in Database

**Symptom**: Database has more rows than unique tweet IDs.

**Cause**: Duplicate detection loading limited tweets (old bug: `.limit(10000)`).

**Solution**:
```python
# Fixed in xscraper_30min_50tweets_with_ai.py line 108:
existing_df = tweets_table.to_pandas()  # Load ALL tweets
# NOT: tweets_table.search().limit(10000).to_pandas()
```

### Issue 3: Flask Not Auto-Refreshing

**Symptom**: Frontend auto-refresh calls `/api/feed` but gets stale data.

**Cause**: `/api/feed` was returning cached `all_items` without reloading from database.

**Solution**:
```python
# Fixed in xscraper_twitter.py:
@app.route('/api/feed')
def get_feed():
    load_data()  # ← ADDED THIS LINE
    # ... return items
```

See [OCTOBER_30_FIX.md](./OCTOBER_30_FIX.md) for complete troubleshooting story.

---

## 📈 Monitoring

### Health Checks

```bash
# Check cron is running
ssh ubuntu@44.225.226.126 "crontab -l | grep xscraper"

# Check latest cron execution
ssh ubuntu@44.225.226.126 "tail -20 /home/ubuntu/logs/xscraper_cron.log"

# Check Flask is running
curl -I http://44.225.226.126:8509

# Check database freshness
ssh ubuntu@44.225.226.126 "python3 << 'EOF'
import lancedb
db = lancedb.connect('s3://sage-unified-feed-lance/tweetss3')
tbl = db.open_table('tweets')
df = tbl.to_pandas()
print(f'Total: {len(df)}, Latest: {df[\"created_at\"].max()}')
EOF"
```

### Key Metrics

- **Cron Success Rate**: Check logs for "✅ Complete"
- **Duplicate Rate**: Should be 70-90% (most tweets already exist)
- **New Tweets per Run**: 5-15 tweets typical
- **Database Growth**: ~50-100 tweets/day
- **Flask Response Time**: < 500ms
- **API Cost**: $0.02/run × 96 runs/day = ~$2/day

---

## 🔧 Configuration

### Twitter List Sources (35+ Accounts)

The system monitors this curated Twitter list:
**List ID**: `1955968749036572718`
**URL**: https://x.com/i/lists/1955968749036572718

**Key Sources**:
- Breaking News: @DeItaone, @FirstSquawk, @LiveSquawk
- Publications: @WSJ, @FT, @Reuters, @CNBC, @Bloomberg
- Analysis: @zerohedge, @MacroAlf
- Banks: @GoldmanSachs, @JPMorgan
- Analysts: @RaoulGMI, @PeterLBrandt, @AdamPosen
- Market Data: @spotgamma, @biancoresearch
- Brazilian: @CNNBrasil, @infomoney, @laurojardim

### AI Enrichment

**Model**: Claude 3.5 Haiku (`claude-3-5-haiku-20241022`)

**Extracted Fields**:
- `keywords`: 3-5 financial terms
- `relevance_score`: 0-10 importance rating
- `sentiment`: positive/neutral/negative
- `category`: Fed/Markets/Economic Data/etc.
- `market_impact`: high/medium/low
- `major_actors`: People, organizations, tickers, countries

**Cost**: ~$0.0001 per tweet

---

## 🎨 Interface Features

### Twitter-like UI
- Dark theme (#15202B background)
- Card-based layout
- Avatar + username + timestamp
- Clickable links (URLs, @mentions, #hashtags)
- AI enrichment badges
- User rating system (1-10 stars)
- Load More pagination (50 tweets/page)
- Auto-refresh countdown timer

### User Ratings
- Click stars to rate (1-10)
- Saved to `user_ratings.json`
- Displays alongside AI score
- 👤 badge for user ratings
- 🤖 badge for AI scores

### Display Format
```
┌─────────────────────────────────────────┐
│ @username • Oct 30, 07:29 AM Brazil     │
│                                         │
│ Tweet text with clickable links and    │
│ @mentions and #hashtags                 │
│                                         │
│ 🏷️ Keywords: Fed, Inflation, Rates     │
│ 👥 Actors: Jerome Powell, Fed, FOMC    │
│ 📊 Impact: HIGH                         │
│ ➖ Neutral  🤖 AI: 8/10  👤 User: 9/10  │
│                                         │
│ ★★★★★ Save                              │
└─────────────────────────────────────────┘
```

---

## 💰 Cost Breakdown

### Monthly Operating Costs

| Component | Per Unit | Units/Day | Daily | Monthly |
|-----------|----------|-----------|-------|---------|
| Apify Tweet Fetch | $0.01 | 96 runs | $0.96 | $28.80 |
| Claude Haiku AI | $0.0001 | ~500 tweets | $0.05 | $1.50 |
| AWS S3 Storage | $0.023/GB | ~1GB | $0.001 | $0.023 |
| AWS Data Transfer | $0.09/GB | ~2GB | $0.18 | $5.40 |
| **TOTAL** | | | **$1.19** | **$35.77** |

### Cost Optimization
- Apify: 76% of cost (can optimize to 30-minute intervals)
- AI: Negligible cost due to Haiku efficiency
- S3: Minimal storage footprint with deduplication

---

## 📚 Related Documentation

- [ARCHITECTURE.md](./ARCHITECTURE.md) - Detailed technical architecture
- [SETUP.md](./SETUP.md) - Complete installation guide
- [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) - Debug guide
- [OCTOBER_30_FIX.md](./OCTOBER_30_FIX.md) - Major bug fix case study
- [API.md](./docs/API.md) - API reference
- [DATABASE.md](./docs/DATABASE.md) - LanceDB schema

---

## 🤝 Contributing

This is a personal project but contributions welcome:

1. Fork repository
2. Create feature branch
3. Test thoroughly
4. Submit pull request

---

## 📜 License

MIT License - See LICENSE file

---

## 👨‍💻 Author

**Pedro Ribeiro**

- GitHub: [@prcodex](https://github.com/prcodex)
- Project: Part of ARGUS Intelligence System
- Related: [SAGE AI](https://github.com/prcodex/sage-4.3) (port 8540)

---

## 🙏 Acknowledgments

- Apify for Twitter scraping infrastructure
- Anthropic for Claude AI
- LanceDB for vector database
- AWS for cloud infrastructure

---

**Last Updated**: October 30, 2025  
**Version**: 2.0  
**Status**: Production ✅

