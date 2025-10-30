#!/usr/bin/env python3
"""
XSCRAPER Twitter-like Interface
Flask implementation matching the mockup design
"""

from flask import Flask, render_template, jsonify, request, send_from_directory
import lancedb
import pandas as pd
from datetime import datetime
import pytz
import os
import configparser
import json
import logging
import signal
import sys
import re

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'xscraper-twitter-2025'

# Global variables
all_items = []
user_ratings = {}
brazil_tz = pytz.timezone('America/Sao_Paulo')

def make_links_clickable(text):
    """Convert URLs, @mentions, and #hashtags to clickable links"""
    if not text:
        return text
    
    # Convert t.co links first (preserve them as-is)
    text = re.sub(
        r'(https?://t\.co/[A-Za-z0-9]+)',
        r'<a href="\1" target="_blank" style="color:#1DA1F2">\1</a>',
        text
    )
    
    # Convert other URLs (but not the ones we just converted)
    text = re.sub(
        r'(?<!href=")(https?://(?!t\.co)[^\s<>"{}|\\^`\[\]]+)',
        r'<a href="\1" target="_blank" style="color:#1DA1F2">\1</a>',
        text
    )
    
    # Convert @mentions to profile links (avoid matching @mentions in already converted links)
    text = re.sub(
        r'(?<!x\.com/)@([A-Za-z0-9_]+)',
        r'<a href="https://x.com/\1" target="_blank" style="color:#1DA1F2">@\1</a>',
        text
    )
    
    # Convert #hashtags to search links (avoid matching # in style attributes)
    text = re.sub(
        r'(?<!color:)#([A-Za-z0-9_]+)',
        r'<a href="https://x.com/hashtag/\1" target="_blank" style="color:#1DA1F2">#\1</a>',
        text
    )
    
    return text

def extract_tweet_url(raw_data):
    """Extract tweet URL from raw_data JSON"""
    try:
        if isinstance(raw_data, str):
            data = json.loads(raw_data)
        else:
            data = raw_data
        
        # Try to get URL from the data
        url = data.get('url') or data.get('twitterUrl')
        return url
    except:
        return None

def load_user_ratings():
    """Load saved user ratings from JSON file"""
    global user_ratings
    ratings_file = "user_ratings.json"
    if os.path.exists(ratings_file):
        with open(ratings_file, 'r') as f:
            user_ratings = json.load(f)
    logger.info(f"Loaded {len(user_ratings)} user ratings")
    return user_ratings

def save_rating(item_id, rating):
    """Save a rating to the JSON file"""
    global user_ratings
    ratings_file = "user_ratings.json"
    
    # Load existing ratings
    if os.path.exists(ratings_file):
        with open(ratings_file, 'r') as f:
            user_ratings = json.load(f)
    
    # Add/update rating
    user_ratings[str(item_id)] = {
        'rating': float(rating), 
        'rated_at': datetime.now().isoformat()
    }
    
    # Save to file
    with open(ratings_file, 'w') as f:
        json.dump(user_ratings, f, indent=2)
    
    return True

def load_data():
    """Load data from LanceDB"""
    global all_items
    
    logger.info("Loading data from LanceDB...")
    
    # Load AWS credentials
    cred_path = os.path.expanduser("~/.aws/credentials")
    config = configparser.ConfigParser()
    config.read(cred_path)
    
    try:
        # Connect to LanceDB
        db = lancedb.connect(
            "s3://sage-unified-feed-lance/tweetss3",
            storage_options={
                "aws_access_key_id": config['default']['aws_access_key_id'],
                "aws_secret_access_key": config['default']['aws_secret_access_key'],
                "region": "us-west-2"
            }
        )
        
        # Load tweets
        logger.info("Loading tweets...")
        tweets_table = db.open_table("tweets")
        tweets = tweets_table.to_pandas().sort_values("created_at", ascending=False).head(2000)
        tweets['type'] = 'tweet'
        tweets['source'] = tweets['username']
        
        # Load news
        logger.info("Loading news...")
        news_table = db.open_table("market_news")
        news = news_table.search().limit(300).to_pandas()
        news['type'] = 'news'
        news['created_at'] = news['published_at']
        news['created_at_et'] = news['published_at_et']
        news['text'] = news['title']
        news['username'] = news['source']
        
        # Combine and sort
        cols = ['id', 'username', 'text', 'created_at', 'created_at_et', 'keywords', 'ai_enrichment', 'type', 'raw_data']
        
        # Ensure all columns exist
        for df in [tweets, news]:
            for col in cols:
                if col not in df.columns:
                    df[col] = ''
        
        combined = pd.concat([tweets[cols], news[cols]]).sort_values('created_at', ascending=False)
        combined = combined.sort_values('created_at', ascending=False)
        
        # Process each item
        enriched = []
        logger.info(f"Processing {len(combined)} items...")
        for idx, row in combined.iterrows():
            try:
                item = row.to_dict()
                
                # Debug logging for first few items
                if idx < 3:
                    logger.info(f"Item {idx}: created_at={item.get('created_at')}, created_at_et={item.get('created_at_et')}")
                
                # Make links in text clickable
                # Detect retweets BEFORE link conversion
                original_text = item.get('text', '')
                is_retweet = original_text.strip().startswith('RT @')
                
                # Make links in text clickable
                if item.get('text'):
                    item['text'] = make_links_clickable(item['text'])
                
                # Extract tweet URL from raw_data
                if item.get('raw_data'):
                    tweet_url = extract_tweet_url(item['raw_data'])
                    if tweet_url:
                        item['tweet_url'] = tweet_url
                else:
                    item['tweet_url'] = None
                
                # Parse keywords
                if item.get('keywords') and item['keywords'] != '':
                    try:
                        keywords = json.loads(item['keywords'])
                        if isinstance(keywords, list):
                            item['keywords_list'] = keywords[:5]
                        else:
                            item['keywords_list'] = []
                    except:
                        item['keywords_list'] = []
                else:
                    item['keywords_list'] = []
                
                # Parse AI enrichment
                if item.get('ai_enrichment'):
                    try:
                        enrichment = json.loads(item['ai_enrichment'])
                        item['ai_score'] = enrichment.get('relevance_score', 0)
                        item['category'] = enrichment.get('category', '').replace('_', ' ').title()
                        item['sentiment'] = enrichment.get('sentiment', 'neutral')
                        item['market_impact'] = enrichment.get('market_impact', '')
                        
                        # Extract major actors (up to 7)
                        major_actors = enrichment.get('major_actors', [])
                        if isinstance(major_actors, list):
                            item['major_actors'] = major_actors[:7]
                        else:
                            item['major_actors'] = []
                        
                        # Extract themes/keywords (up to 7)
                        themes = enrichment.get('keywords', [])
                        if isinstance(themes, list):
                            item['themes'] = themes[:7]
                        else:
                            item['themes'] = []
                    except:
                        item['ai_score'] = 0
                        item['category'] = ''
                        item['sentiment'] = 'neutral'
                        item['market_impact'] = ''
                        item['major_actors'] = []
                        item['themes'] = []
                else:
                    item['ai_score'] = 0
                    item['category'] = ''
                    item['sentiment'] = 'neutral'
                    item['market_impact'] = ''
                    item['major_actors'] = []
                    item['themes'] = []
                
                # Check user rating
                item_id = str(item['id'])
                if item_id in user_ratings:
                    item['user_rating'] = user_ratings[item_id]['rating']
                else:
                    item['user_rating'] = None
                
                # Format time - with multiple fallbacks
                time_formatted = False
                
                # Try various timestamp fields
                for time_field in ['created_at', 'created_at_et', 'fetched_at', 'published_at']:
                    if not time_formatted and time_field in item and pd.notna(item.get(time_field)):
                        try:
                            # Get the timestamp value
                            ts_value = item[time_field]
                            
                            # Parse it
                            if isinstance(ts_value, str):
                                dt = pd.to_datetime(ts_value)
                            elif hasattr(ts_value, 'to_pydatetime'):
                                dt = ts_value.to_pydatetime()
                            else:
                                dt = pd.to_datetime(ts_value)
                            
                            # Make timezone aware if needed
                            if dt.tzinfo is None:
                                dt = pytz.UTC.localize(dt)
                            
                            now = datetime.now(pytz.UTC)
                            diff = now - dt
                            
                            if diff.days > 7:
                                # Show date for old items
                                item['time_ago'] = dt.strftime('%b %d')
                            elif diff.days > 0:
                                item['time_ago'] = f"{diff.days}d"
                            elif diff.seconds > 3600:
                                hours = diff.seconds // 3600
                                item['time_ago'] = f"{hours}h"
                            elif diff.seconds > 60:
                                minutes = diff.seconds // 60
                                item['time_ago'] = f"{minutes}m"
                            else:
                                item['time_ago'] = "now"
                            
                            time_formatted = True
                            
                            # Add formatted timestamp MM/DD/YY HH:MM in Brazil timezone
                            brazil_dt = dt.astimezone(brazil_tz)
                            item['formatted_time'] = brazil_dt.strftime('%m/%d/%y %H:%M')
                            logger.debug(f"Successfully formatted time from {time_field}: {item['time_ago']}")
                            
                        except Exception as e:
                            logger.debug(f"Failed to format {time_field}: {e}")
                            continue
                
                # Ultimate fallback
                if not time_formatted:
                    item['time_ago'] = "recent"
                    item['formatted_time'] = "N/A"
                    logger.debug(f"Using fallback time for item {item.get('id', 'unknown')}")
                
                # Filter out retweets (detected before link conversion)
                if not is_retweet:
                    enriched.append(item)
                else:
                    logger.debug(f"Filtered retweet from @{item.get('username', 'unknown')}")
                
            except Exception as e:
                logger.error(f"Error processing item: {e}")
                continue
        
        all_items = enriched
        
        # Calculate retweet filtering stats
        total_processed = len(combined)
        retweets_filtered = total_processed - len(enriched)
        logger.info(f"Loaded {len(all_items)} items (filtered {retweets_filtered} retweets from {total_processed} total)")
        
    except Exception as e:
        logger.error(f"Error loading data: {e}")
        all_items = []
    
    return all_items

@app.route('/')
def index():
    """Main page"""
    return render_template('twitter.html', initial_items=all_items[:50])

@app.route('/api/feed')
def get_feed():
    """Get feed data - reloads from database"""
    # Reload data from database to get fresh tweets
    load_data()
    
    page = request.args.get('page', 1, type=int)
    per_page = 50
    
    start = (page - 1) * per_page
    end = start + per_page
    
    items = all_items[start:end] if all_items else []
    
    return jsonify({
        'items': items,
        'page': page,
        'total': len(all_items) if all_items else 0,
        'has_more': end < len(all_items) if all_items else False
    })

@app.route('/api/load_more')
def load_more():
    """Load more tweets with offset and limit"""
    offset = request.args.get('offset', 0, type=int)
    limit = request.args.get('limit', 50, type=int)
    
    logger.info(f"Load more request: offset={offset}, limit={limit}")
    
    # Get items from offset to offset+limit
    items = all_items[offset:offset+limit] if all_items else []
    
    # Calculate if there are more items
    has_more = (offset + limit) < len(all_items) if all_items else False
    next_offset = offset + len(items)
    
    logger.info(f"Returning {len(items)} items, has_more={has_more}, next_offset={next_offset}")
    
    return jsonify({
        'items': items,
        'has_more': has_more,
        'next_offset': next_offset,
        'total': len(all_items) if all_items else 0,
        'loaded': len(items)
    })

@app.route('/api/rate', methods=['POST'])
def rate_item():
    """Save a rating"""
    data = request.json
    item_id = data.get('item_id')
    rating = data.get('rating')
    
    if item_id and rating is not None:
        save_rating(item_id, rating)
        return jsonify({'success': True, 'message': 'Rating saved'})
    
    return jsonify({'success': False, 'message': 'Invalid data'}), 400

@app.route('/api/refresh')
def refresh_data():
    """Refresh data from database"""
    load_data()
    load_user_ratings()
    return jsonify({'success': True, 'items': len(all_items)})

@app.route('/api/debug')
def debug_data():
    """Debug endpoint to check data"""
    sample_items = all_items[:3] if all_items else []
    debug_info = {
        'total_items': len(all_items),
        'sample_items': []
    }
    
    for item in sample_items:
        debug_info['sample_items'].append({
            'id': item.get('id', 'N/A'),
            'username': item.get('username', 'N/A'),
            'time_ago': item.get('time_ago', 'N/A'),
            'created_at': str(item.get('created_at', 'N/A')),
            'created_at_et': item.get('created_at_et', 'N/A'),  # Actually Brazil time now
            'type': item.get('type', 'N/A'),
            'tweet_url': item.get('tweet_url', 'N/A')
        })
    
    return jsonify(debug_info)

def signal_handler(sig, frame):
    """Handle shutdown gracefully"""
    logger.info('Shutting down gracefully...')
    sys.exit(0)

if __name__ == '__main__':
    # Set up signal handler
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Load data on startup
    load_user_ratings()
    load_data()
    
    # Run the app
    logger.info("Starting XSCRAPER Twitter interface on port 8509...")
    app.run(
        host='0.0.0.0',
        port=8509,
        debug=False
    )
