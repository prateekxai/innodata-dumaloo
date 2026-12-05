# Hosting Kernle AI on AWS

One EC2 server runs the web app in Docker behind [Caddy](https://caddyserver.com), which gets an
HTTPS certificate automatically. By default the site asks for one shared password; it can instead
have per-user accounts (`ACCOUNTS=1`) or be open to everyone (`NO_AUTH=1`). Generated runs live in a
Docker volume on the server and survive restarts and updates.

```
browser ──HTTPS──▶ EC2 (Ubuntu 24.04, Elastic IP)
                     ├─ caddy   :80/:443   certificates, HTTPS, compression
                     └─ app     :8080      vtf serve --public (password, accounts or open)
                                            └─ volume "runs" → /app/out
```

## What it costs

The defaults stay inside the AWS Free Tier: `t2.micro` is the only free-tier server type in
ap-southeast-2 (`aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true`).

| Item | Default | Free Tier allowance |
|---|---|---|
| Server | `t2.micro` (1 vCPU, 1 GB + 2 GB swap), standard CPU credits | 750 hours a month |
| Disk | 20 GB gp3 | 30 GB a month |
| Public IPv4 (Elastic IP, attached) | 1 | 750 hours a month |
| Data out | | 100 GB a month |

One server running all month fits these allowances; a second server, a bigger type or a detached
Elastic IP does not. On the newer free plan, usage is taken from your credits instead. A larger
`INSTANCE_TYPE` (for example `t3.small`) is faster but is paid. Model evaluation is billed separately
by Anthropic, OpenAI or Cerebras, only when you run it. `destroy.sh` deletes everything.

## One-time setup

1. An AWS project or account, signed in to the AWS CLI v2 with browser sign-in (no access keys):

   ```bash
   aws configure set region ap-southeast-2 --profile kernle-ai   # your project's Region
   aws login --region ap-southeast-2 --profile kernle-ai
   aws sts get-caller-identity --profile kernle-ai               # check it works
   ```

   The scripts use the `kernle-ai` profile and its Region; set `AWS_PROFILE` to use another.
   Credentials last 12 hours and renew themselves for 90 days; after that, run `aws login` again.
2. Git Bash (Windows), or any shell on macOS or Linux, with `ssh`, `scp`, `tar` and `curl`.

## Deploy

From the project folder:

```bash
VTF_PASSWORD='a-long-password-you-choose' ./deploy/aws/deploy.sh
```

The first run takes about 10 minutes: it creates the key pair, firewall, server and Elastic IP, waits
for Docker to install, uploads the app and builds it. It ends by printing the address, for example
`https://3-91-20-4.sslip.io`. [sslip.io](https://sslip.io) turns the IP address into a host name, so
HTTPS works without buying a domain.

Your own domain instead: point an `A` record at the server's IP, then run
`DOMAIN=kernle.example.com ./deploy/aws/deploy.sh`.

## Day to day

| Task | Command |
|---|---|
| Ship code changes | `./deploy/aws/deploy.sh` (keeps the password and every run) |
| Follow the logs | `./deploy/aws/ssh.sh logs` |
| Restart | `./deploy/aws/ssh.sh restart` |
| Shell on the server | `./deploy/aws/ssh.sh` |
| Change the password | `VTF_PASSWORD='new-one' ./deploy/aws/deploy.sh` (everyone is signed out) |
| Sign up / sign in pages, one private dashboard per account | `ACCOUNTS=1 ./deploy/aws/deploy.sh` (kept on later deploys; `ACCOUNTS=0` turns it off) |
| Open the site to everyone (no sign-in) | `NO_AUTH=1 ./deploy/aws/deploy.sh` (kept on later deploys) |
| Turn sign-in back on | `NO_AUTH=0 ./deploy/aws/deploy.sh` |
| Add an API key | `ANTHROPIC_API_KEY=sk-... ./deploy/aws/deploy.sh`, or Settings in the app (lasts until the next deploy) |
| Pause billing for the server | `aws ec2 stop-instances --instance-ids $(cat deploy/aws/.state/instance_id)`; `deploy.sh` starts it again |
| Delete everything | `./deploy/aws/destroy.sh` |

## Security

- With sign-in on, everything but `/login` and `/healthz` needs the password; the session cookie is HttpOnly, SameSite=Strict and Secure.
- With `ACCOUNTS=1` anyone can create an account; passwords are stored as salted scrypt hashes in
  SQLite (`out/.accounts/users.sqlite3` in the runs volume), and each account sees only its own runs
  and jobs. API keys stay server-wide, so only the owner sets them.
- With `NO_AUTH=1` anyone with the address can view, start and cancel jobs, delete runs and save API keys in
  Settings. Don't put a paid API key on the server while it is open: visitors could spend it.
- Only the page's own origin can start jobs, and wrong passwords are slowed down.
- SSH is open only to the IP address you deployed from. If your IP changes, add the new one to the
  `kernle-ai-sg` security group in the EC2 console.
- `deploy/aws/.state/` holds the SSH key and the server's settings, including the password. Git
  ignores it. Keep it private and don't delete it while the server exists.
- The server installs security updates by itself.
