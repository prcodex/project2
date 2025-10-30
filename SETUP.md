# XSCRAPER Setup Guide

## 📋 Prerequisites

### System Requirements
- **OS**: Linux (Ubuntu 20.04+), macOS, or Windows with WSL
- **Python**: 3.10 or higher
- **Memory**: 512MB minimum, 1GB recommended
- **Disk**: 1GB free space
- **Network**: Stable internet connection

### Required Accounts
1. **AWS Account** - For S3 storage (LanceDB)
2. **Apify Account** - For Twitter scraping
3. **Anthropic Account** - For Claude AI

---

## 🔑 API Keys Setup

### 1. AWS Credentials

Create AWS account at https://aws.amazon.com/

**Get Access Keys**:
1. Go to AWS Console → IAM → Users
2. Create new user or use existing
3. Attach policy: `AmazonS3FullAccess`
4. Generate Access Key

**Configure locally**:
```bash
mkdir -p ~/.aws
cat > ~/.aws/credentials << 'EOF'
[default]
aws_access_key_id = YOUR_AWS_ACCESS_KEY
aws_secret_access_key = YOUR_AWS_SECRET_KEY
region = us-west-2
EOF
```

### 2. Apify API Key

Create account at https://apify.com/

**Get API Key**:
1. Go to Settings → Integrations
2. Copy API Token

**Set environment variable**:
```bash
export APIFY_API_KEY="apify_api_YOUR_KEY_HERE"
```

### 3. Anthropic API Key

Create account at https://console.anthropic.com/

**Get API Key**:
1. Go to API Keys section
2. Create new key

**Set environment variable**:
```bash
export ANTHROPIC_API_KEY="sk-ant-api03-YOUR_KEY_HERE"
```

---

## 🚀 Installation

### Option 1: Quick Install (Recommended)

```bash
# 1. Clone repository
git clone https://github.com/prcodex/project2.git
cd project2

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment
cp .env.example .env
# Edit .env with your API keys

# 5. Initialize database (optional - creates S3 bucket)
python scripts/init_database.py

# 6. Test installation
python scripts/health_check.sh
```

### Option 2: Manual Install

```bash
# 1. Install Python packages
pip install Flask==3.1.3
pip install lancedb==0.14.0
pip install pandas==2.2.3
pip install apify-client==1.9.0
pip install anthropic==0.39.0
pip install pytz==2024.2
pip install boto3==1.35.73
pip install s3fs==2024.10.0

# 2. Clone repository
git clone https://github.com/prcodex/project2.git
cd project2

# 3. Configure environment variables
export APIFY_API_KEY="your_key_here"
export ANTHROPIC_API_KEY="your_key_here"
export AWS_ACCESS_KEY_ID="your_key_here"
export AWS_SECRET_ACCESS_KEY="your_secret_here"
```

---

## 🗄️ Database Setup

### Create S3 Bucket (First Time Only)

```bash
# Using AWS CLI
aws s3 mb s3://your-xscraper-bucket --region us-west-2

# Or using Python
python << 'EOF'
import boto3
s3 = boto3.client('s3')
s3.create_bucket(
    Bucket='your-xscraper-bucket',
    CreateBucketConfiguration={'LocationConstraint': 'us-west-2'}
)
EOF
```

### Initialize LanceDB

```bash
python << 'EOF'
import lancedb
import pandas as pd
import pyarrow as pa

# Define schema
schema = pa.schema([
    pa.field("id", pa.string()),
    pa.field("text", pa.string()),
    pa.field("created_at", pa.timestamp('us')),
    pa.field("username", pa.string()),
    pa.field("keywords", pa.list_(pa.string())),
    pa.field("ai_enrichment", pa.string()),  # JSON string
    pa.field("major_actors", pa.string()),   # JSON string
    pa.field("raw_data", pa.string())        # JSON string
])

# Create database
db = lancedb.connect("s3://your-xscraper-bucket/tweetss3")

# Create empty table
db.create_table("tweets", schema=schema)

print("✅ Database initialized")
EOF
```

---

## ⚙️ Configuration

### Environment Variables

Create `.env` file:
```bash
# API Keys
APIFY_API_KEY=YOUR_APIFY_API_KEY_HERE
ANTHROPIC_API_KEY=sk-ant-api03-YOUR_KEY
AWS_ACCESS_KEY_ID=YOUR_AWS_KEY
AWS_SECRET_ACCESS_KEY=YOUR_AWS_SECRET

# S3 Configuration
S3_BUCKET=your-xscraper-bucket
S3_REGION=us-west-2

# Twitter List
TWITTER_LIST_ID=1955968749036572718

# Flask Configuration
FLASK_PORT=8509
FLASK_HOST=0.0.0.0
FLASK_DEBUG=False

# Update Intervals
CRON_INTERVAL=15  # minutes
REFRESH_INTERVAL=5  # minutes
```

### Twitter List Setup

1. Go to https://x.com/lists
2. Create a new list
3. Add financial accounts to monitor
4. Get list ID from URL: `https://x.com/i/lists/YOUR_LIST_ID`
5. Update `TWITTER_LIST_ID` in `.env`

---

## 🧪 Testing

### 1. Test Data Fetch

```bash
cd src/cron
python xscraper_30min_50tweets_with_ai.py
```

**Expected Output**:
```
🚀 XSCRAPER 30-Minute Tweet Update + AI Enrichment
⏰ 2025-10-30 07:15 AM ET

1️⃣ Connecting to LanceDB on S3...
✅ Connected to database

2️⃣ Loading existing tweet IDs...
✅ Found 0 existing tweets

3️⃣ Fetching latest 50 tweets...
✅ Apify run completed

4️⃣ Processing and enriching tweets...
   [1] Enriching @CNNBrasil...
   [2] Enriching @infomoney...
   ...
   📊 Fetched: 50
   ✅ New: 50
   🔄 Duplicates: 0

5️⃣ Saving 50 enriched tweets...
✅ Saved successfully
   💰 Cost: $0.0250

✅ Complete at 07:15 AM ET
```

### 2. Test Flask App

```bash
cd src/webapp
python xscraper_twitter.py
```

**Expected Output**:
```
INFO:__main__:Loaded 103 user ratings
INFO:__main__:Loading data from LanceDB...
INFO:__main__:Loaded 50 items (filtered 0 retweets from 50 total)
INFO:__main__:Starting XSCRAPER Twitter interface on port 8509...
 * Serving Flask app 'xscraper_twitter'
 * Running on http://0.0.0.0:8509
```

**Open browser**: http://localhost:8509

### 3. Health Check

```bash
# Run health check script
bash scripts/health_check.sh
```

**Expected Output**:
```
✅ Python version: 3.10.12
✅ Flask installed
✅ LanceDB installed
✅ Anthropic installed
✅ AWS credentials configured
✅ S3 bucket accessible
✅ Database table exists
✅ Latest tweet: 2025-10-30 11:15:00
✅ Flask responding on port 8509
```

---

## 🔄 Running in Production

### Option 1: Systemd Service (Linux)

**Create service file**:
```bash
sudo nano /etc/systemd/system/xscraper.service
```

```ini
[Unit]
Description=XSCRAPER Flask Application
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/project2/src/webapp
Environment="APIFY_API_KEY=your_key"
Environment="ANTHROPIC_API_KEY=your_key"
ExecStart=/usr/bin/python3 xscraper_twitter.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Enable and start**:
```bash
sudo systemctl daemon-reload
sudo systemctl enable xscraper
sudo systemctl start xscraper
sudo systemctl status xscraper
```

### Option 2: Screen/Tmux (Quick Start)

```bash
# Using screen
screen -S xscraper
cd src/webapp
python xscraper_twitter.py
# Press Ctrl+A, then D to detach

# Reattach later
screen -r xscraper
```

### Option 3: Nohup (Background Process)

```bash
cd src/webapp
nohup python3 xscraper_twitter.py > xscraper.log 2>&1 &

# Check process
ps aux | grep xscraper_twitter.py

# View logs
tail -f xscraper.log
```

---

## ⏰ Cron Setup

### Install Cron Job

```bash
# Edit crontab
crontab -e

# Add this line (runs every 15 minutes)
*/15 * * * * cd /home/ubuntu/project2/src/cron && /usr/bin/python3 xscraper_30min_50tweets_with_ai.py >> /home/ubuntu/logs/xscraper_cron.log 2>&1
```

### Create Log Directory

```bash
mkdir -p ~/logs
```

### Verify Cron

```bash
# List cron jobs
crontab -l

# Check cron logs
tail -f ~/logs/xscraper_cron.log

# Check system cron logs
grep CRON /var/log/syslog | grep xscraper | tail -20
```

---

## 🌐 Nginx Reverse Proxy (Optional)

### Install Nginx

```bash
sudo apt update
sudo apt install nginx
```

### Configure

```bash
sudo nano /etc/nginx/sites-available/xscraper
```

```nginx
server {
    listen 80;
    server_name yourdomain.com;
    
    location /xscraper {
        proxy_pass http://localhost:8509;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

**Enable and restart**:
```bash
sudo ln -s /etc/nginx/sites-available/xscraper /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

**Access**: http://yourdomain.com/xscraper

---

## 🔧 Troubleshooting

### Problem: "ModuleNotFoundError"

**Solution**:
```bash
# Activate virtual environment
source venv/bin/activate

# Reinstall requirements
pip install -r requirements.txt
```

### Problem: "AWS credentials not found"

**Solution**:
```bash
# Check credentials file
cat ~/.aws/credentials

# Or set environment variables
export AWS_ACCESS_KEY_ID="your_key"
export AWS_SECRET_ACCESS_KEY="your_secret"
```

### Problem: "Port 8509 already in use"

**Solution**:
```bash
# Find process using port
lsof -i :8509

# Kill process
kill -9 PID

# Or change port in code
# Edit xscraper_twitter.py: app.run(port=8510)
```

### Problem: "No tweets loading"

**Solution**:
```bash
# 1. Check database
python << 'EOF'
import lancedb
db = lancedb.connect('s3://your-bucket/tweetss3')
tbl = db.open_table('tweets')
df = tbl.to_pandas()
print(f'Total tweets: {len(df)}')
EOF

# 2. If empty, run fetcher manually
cd src/cron
python xscraper_30min_50tweets_with_ai.py

# 3. Restart Flask
cd src/webapp
python xscraper_twitter.py
```

### Problem: "Apify quota exceeded"

**Solution**:
```bash
# Check Apify usage
# Go to https://console.apify.com/account/usage

# Reduce cron frequency
# Change from */15 to */30 in crontab
crontab -e
*/30 * * * * ...
```

---

## 📊 Monitoring

### Daily Health Checks

```bash
# Create daily check script
cat > ~/daily_check.sh << 'EOF'
#!/bin/bash
echo "=== XSCRAPER Health Check ==="
echo "Date: $(date)"
echo ""

# Check cron execution
echo "Last cron run:"
grep "Complete at" ~/logs/xscraper_cron.log | tail -1

# Check database
python3 << 'PYTHON'
import lancedb
db = lancedb.connect('s3://your-bucket/tweetss3')
tbl = db.open_table('tweets')
df = tbl.to_pandas()
print(f"Total tweets: {len(df)}")
print(f"Latest tweet: {df['created_at'].max()}")
PYTHON

# Check Flask
curl -I http://localhost:8509 2>/dev/null | head -1
EOF

chmod +x ~/daily_check.sh
./daily_check.sh
```

### Set Up Alerts (Optional)

```bash
# Add to crontab for daily email report
0 9 * * * ~/daily_check.sh | mail -s "XSCRAPER Daily Report" your@email.com
```

---

## 🎓 Next Steps

1. ✅ Verify all components working
2. ✅ Let cron run for 24 hours to collect data
3. ✅ Monitor logs for errors
4. ✅ Customize Twitter list with your accounts
5. ✅ Adjust update intervals based on needs
6. ✅ Set up backups (see DEPLOYMENT.md)
7. ✅ Configure monitoring (see MONITORING.md)

---

## 📚 Additional Resources

- [Architecture Guide](./ARCHITECTURE.md)
- [API Documentation](./docs/API.md)
- [Troubleshooting Guide](./TROUBLESHOOTING.md)
- [Deployment Guide](./docs/DEPLOYMENT.md)

---

## 🆘 Getting Help

**Common Issues**: See [TROUBLESHOOTING.md](./TROUBLESHOOTING.md)

**GitHub Issues**: https://github.com/prcodex/project2/issues

**Documentation**: All `.md` files in repository

---

**Last Updated**: October 30, 2025  
**Version**: 1.0

