# Modal GPU (free credits) for damage model training

Use this when you are ready to move beyond the demo CPU/simulated trainer on Lightsail.

## 1. Create Modal account

1. Go to [https://modal.com](https://modal.com) and sign up (GitHub login is fine).
2. Open **Settings → API Tokens** and create a token.
3. You will get **Modal Token ID** and **Modal Token Secret** (treat like a password).

## 2. Add secrets

### GitHub (for future CI train jobs)

Repository → **Settings → Secrets and variables → Actions**:

- `MODAL_TOKEN_ID`
- `MODAL_TOKEN_SECRET`

### Lightsail production

In `/var/www/offmarketstream/deploy/.env.production` on the server:

```bash
MODAL_TOKEN_ID=ak-...
MODAL_TOKEN_SECRET=as-...
```

Then:

```bash
sudo systemctl restart offmarketstream-api
```

The admin **Model training** page shows **Modal GPU: ready** when both are set.

## 3. AWS (already planned)

Same file or GitHub secrets:

```bash
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
TRAIN_S3_BUCKET=your-bucket-name
```

Optional prefix (default `offmarketstream`):

```bash
TRAIN_S3_PREFIX=offmarketstream
```

## 4. What happens today vs next

| Today | Next (when you wire Modal worker) |
|--------|-----------------------------------|
| Labels → zip → S3 | Same |
| Simulated epochs in admin UI | Real YOLO fine-tune on Modal GPU |
| Max **4** runs (demo cap) | Same cap unless you change `TRAINING_MAX_RUNS` |

We will add `ml/modal_train.py` and point `training_runner` at it once your Modal token is in place.

## 5. Free credit expectations

Modal gives **starter credits** on signup — enough for a few short fine-tunes (your demo **4 runs**). Use small epoch counts (10–15) and our minimum **5** labels to stay within free tier for presentations.