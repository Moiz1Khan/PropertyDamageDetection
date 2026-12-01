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

`modal profile activate ryzenop5155` is only for your **local** Modal CLI. Production uses `MODAL_TOKEN_ID` + `MODAL_TOKEN_SECRET` on the server (or GitHub Actions secrets on deploy). The profile name is not sent to the API.

## 2b. Credits and billing (Starter)

Modal **Starter** includes about **$30/month in free compute credits** ([pricing](https://modal.com/pricing)). Usage is **pay-as-you-go by the second** while a GPU/CPU container is actually running — not while the admin UI shows progress on Lightsail.

Typical GPUs for our YOLO fine-tune (small dataset, ~10–15 epochs):

| GPU | Approx. $/hour | ~10 min job | 4 demo runs (~40 min GPU total) |
|-----|----------------|-------------|----------------------------------|
| **T4** (recommended for demo) | ~$0.59 | ~$0.10 | **~$0.40** |
| **L4** | ~$0.80 | ~$0.13 | ~$0.50 |
| **A10** | ~$1.10 | ~$0.18 | ~$0.75 |

So with **$30 free credits**, four short presentation runs on a **T4** should stay well inside the free bucket unless you run long jobs or many retries. Check **Modal dashboard → Workspace → Usage** for the exact “42%” / dollar meter — that is Modal-side compute only (not Lightsail or RentCast).

Set a **workspace budget** in Modal if you want a hard cap (e.g. $5) so training cannot burn past your comfort zone before we wire the worker.

**Today:** **Start cloud training** on the admin page runs a real **T4** fine-tune via `ml/modal_train.py` (dataset sent directly — no S3). GitHub Actions deploys the Modal app when `ml/modal_train.py` changes.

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