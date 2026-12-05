#!/usr/bin/env bash
# Deploy Kernle AI to one EC2 server, or update the one already deployed.
#
#   VTF_PASSWORD='choose-a-long-password' ./deploy/aws/deploy.sh
#
# First run: creates a key pair, a security group (SSH from your IP only; HTTP and HTTPS open), an
# Ubuntu 24.04 instance with an Elastic IP, then uploads the app and starts it with Docker Compose
# behind Caddy (automatic HTTPS). Later runs: upload the current code and rebuild; runs are kept.
#
# Settings (environment variables):
#   VTF_PASSWORD     sign-in password, 8+ characters, no spaces (asked for if unset; kept on the server after the first run)
#   ACCOUNTS=1       sign up / sign in pages: people create a username and password, and each account
#                    has its own private runs (stored in SQLite on the server). ACCOUNTS=0 turns it off.
#   NO_AUTH=1        no sign-in: anyone with the address can use the site. NO_AUTH=0 turns sign-in back on.
#                    ACCOUNTS and NO_AUTH are kept on the server, like the password.
#   AWS_PROFILE      AWS CLI profile, default kernle-ai
#   AWS_REGION       region (default: the profile's region; projects on the new AWS experience must use theirs)
#   INSTANCE_TYPE    default t2.micro (1 vCPU, 1 GB), the free-tier type in ap-southeast-2. Burstable
#                    types run in "standard" CPU-credit mode, so they never add surplus-credit charges.
#   DISK_GB          root disk size, default 20
#   DOMAIN           your own domain, pointed at the server's IP. Default: <ip>.sslip.io, which needs no DNS setup
#   HTTP_ONLY=1      serve plain HTTP on port 80 (no certificate)
#   NAME             resource name prefix, default kernle-ai
#   ANTHROPIC_API_KEY / OPENAI_API_KEY / CEREBRAS_API_KEY   passed to the server if set here
#
# Works in Git Bash on Windows, and on macOS and Linux. Needs the AWS CLI v2, ssh, scp and tar.
set -euo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"   # Git Bash: don't turn /aws/... into C:/Program Files/Git/aws/...
export AWS_PROFILE="${AWS_PROFILE:-kernle-ai}"   # the profile set up with `aws login --profile kernle-ai`

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
STATE="$HERE/.state"
NAME="${NAME:-kernle-ai}"
INSTANCE_TYPE="${INSTANCE_TYPE:-t2.micro}"
DISK_GB="${DISK_GB:-20}"
mkdir -p "$STATE"

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()  { printf '\nError: %s\n' "$*" >&2; exit 1; }
awsq() { aws --region "$REGION" "$@" | tr -d '\r'; }   # the Windows CLI ends text output with CRLF
save() { printf '%s' "$2" > "$STATE/$1"; }
load() { [ -f "$STATE/$1" ] && cat "$STATE/$1" || true; }

command -v aws >/dev/null || die "the AWS CLI isn't installed: https://aws.amazon.com/cli/ (Windows: winget install Amazon.AWSCLI)"
for tool in ssh scp tar curl; do command -v "$tool" >/dev/null || die "$tool is missing"; done
REGION="${AWS_REGION:-$(aws configure get region 2>/dev/null | tr -d '\r' || true)}"
REGION="${REGION:-us-east-1}"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text 2>/dev/null | tr -d '\r')" \
  || die "profile $AWS_PROFILE has no working credentials. Sign in again: aws login --profile $AWS_PROFILE"
say "AWS profile $AWS_PROFILE, project account $ACCOUNT, region $REGION"

KEY="$STATE/$NAME.pem"
SSH_OPTS=(-i "$KEY" -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$STATE/known_hosts" -o ConnectTimeout=8 -o ServerAliveInterval=30)

# ------------------------------------------------------------------ the server
INSTANCE_ID="$(load instance_id)"
if [ -n "$INSTANCE_ID" ]; then
  STATUS="$(awsq ec2 describe-instances --instance-ids "$INSTANCE_ID" --query 'Reservations[0].Instances[0].State.Name' --output text 2>/dev/null || echo gone)"
  case "$STATUS" in
    running) ;;
    stopped) say "Starting the stopped server"; awsq ec2 start-instances --instance-ids "$INSTANCE_ID" >/dev/null; aws --region "$REGION" ec2 wait instance-running --instance-ids "$INSTANCE_ID" ;;
    pending) aws --region "$REGION" ec2 wait instance-running --instance-ids "$INSTANCE_ID" ;;
    *) say "The server recorded in $STATE is $STATUS; creating a new one"; INSTANCE_ID="" ;;
  esac
fi

if [ -z "$INSTANCE_ID" ]; then
  if [ ! -s "$KEY" ]; then
    say "Creating key pair $NAME-key (saved to deploy/aws/.state, which git ignores)"
    aws --region "$REGION" ec2 delete-key-pair --key-name "$NAME-key" >/dev/null 2>&1 || true
    awsq ec2 create-key-pair --key-name "$NAME-key" --key-type ed25519 --query KeyMaterial --output text > "$KEY"
    chmod 600 "$KEY"
  fi

  VPC_ID="$(awsq ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)"
  [ "$VPC_ID" != "None" ] && [ -n "$VPC_ID" ] || die "no default VPC in $REGION. Create one: aws ec2 create-default-vpc --region $REGION"

  SG_ID="$(load sg_id)"
  if [ -z "$SG_ID" ]; then
    SG_ID="$(awsq ec2 describe-security-groups --filters Name=group-name,Values="$NAME-sg" Name=vpc-id,Values="$VPC_ID" --query 'SecurityGroups[0].GroupId' --output text)"
    if [ "$SG_ID" = "None" ] || [ -z "$SG_ID" ]; then
      say "Creating security group $NAME-sg"
      SG_ID="$(awsq ec2 create-security-group --group-name "$NAME-sg" --description "Kernle AI web server" --vpc-id "$VPC_ID" --query GroupId --output text)"
      MY_IP="$(curl -fsS https://checkip.amazonaws.com | tr -d '\r\n ')"
      awsq ec2 authorize-security-group-ingress --group-id "$SG_ID" --ip-permissions \
        "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$MY_IP/32,Description=ssh-from-deployer}]" \
        "IpProtocol=tcp,FromPort=80,ToPort=80,IpRanges=[{CidrIp=0.0.0.0/0}]" \
        "IpProtocol=tcp,FromPort=443,ToPort=443,IpRanges=[{CidrIp=0.0.0.0/0}]" >/dev/null
    fi
    save sg_id "$SG_ID"
  fi

  AMI="$(awsq ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id --query Parameter.Value --output text)"
  USER_DATA="$HERE/user-data.sh"   # the Windows AWS CLI needs C:/... rather than /c/...
  command -v cygpath >/dev/null && USER_DATA="$(cygpath -m "$USER_DATA")"
  CREDITS=(); case "$INSTANCE_TYPE" in t2.*|t3.*|t3a.*|t4g.*) CREDITS=(--credit-specification CpuCredits=standard) ;; esac
  say "Launching $INSTANCE_TYPE from Ubuntu 24.04 ($AMI)"
  INSTANCE_ID="$(awsq ec2 run-instances --image-id "$AMI" --instance-type "$INSTANCE_TYPE" --key-name "$NAME-key" \
    --security-group-ids "$SG_ID" "${CREDITS[@]}" --user-data "file://$USER_DATA" \
    --block-device-mappings "DeviceName=/dev/sda1,Ebs={VolumeSize=$DISK_GB,VolumeType=gp3,DeleteOnTermination=true}" \
    --metadata-options HttpTokens=required,HttpEndpoint=enabled \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" "ResourceType=volume,Tags=[{Key=Name,Value=$NAME}]" \
    --query 'Instances[0].InstanceId' --output text)"
  save instance_id "$INSTANCE_ID"
  aws --region "$REGION" ec2 wait instance-running --instance-ids "$INSTANCE_ID"
fi

ALLOC_ID="$(load alloc_id)"
if [ -z "$ALLOC_ID" ]; then
  say "Allocating an Elastic IP, so the address survives restarts"
  ALLOC_ID="$(awsq ec2 allocate-address --domain vpc --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NAME}]" --query AllocationId --output text)"
  save alloc_id "$ALLOC_ID"
fi
awsq ec2 associate-address --instance-id "$INSTANCE_ID" --allocation-id "$ALLOC_ID" --allow-reassociation >/dev/null
IP="$(awsq ec2 describe-addresses --allocation-ids "$ALLOC_ID" --query 'Addresses[0].PublicIp' --output text)"
save ip "$IP"
say "Server $INSTANCE_ID at $IP"

say "Waiting for the server to finish its first-boot setup (Docker install takes 2-4 minutes)"
for i in $(seq 1 90); do
  if ssh "${SSH_OPTS[@]}" -o BatchMode=yes "ubuntu@$IP" 'test -f /var/lib/cloud/instance/kernle-ready' 2>/dev/null; then break; fi
  [ "$i" = 90 ] && die "the server didn't finish setting up. Check: ssh -i $KEY ubuntu@$IP 'sudo tail -50 /var/log/cloud-init-output.log'"
  sleep 10
done

# ------------------------------------------------------------------ settings on the server
if [ -n "${DOMAIN:-}" ]; then SITE="$DOMAIN"; else SITE="${IP//./-}.sslip.io"; fi
[ "${HTTP_ONLY:-}" = 1 ] && SITE=":80"

# Settings already on the server are kept unless you pass new ones.
REMOTE_ENV="$(ssh "${SSH_OPTS[@]}" "ubuntu@$IP" 'cat /opt/kernle/deploy/aws/.env 2>/dev/null || true')"
remote() { printf '%s\n' "$REMOTE_ENV" | sed -n "s/^$1=//p" | tr -d '\r'; }
NO_AUTH="${NO_AUTH:-$(remote VTF_NO_AUTH)}"
[ "$NO_AUTH" = 1 ] || NO_AUTH=0
ACCOUNTS="${ACCOUNTS:-$(remote VTF_ACCOUNTS)}"
[ "$ACCOUNTS" = 1 ] || ACCOUNTS=0
VTF_PASSWORD="${VTF_PASSWORD:-$(remote VTF_PASSWORD)}"
if [ "$NO_AUTH" = 0 ] && [ "$ACCOUNTS" = 0 ] && [ -z "$VTF_PASSWORD" ]; then
  read -r -s -p "Choose a sign-in password for the site (8+ characters, no spaces): " VTF_PASSWORD; echo
fi
if [ -n "$VTF_PASSWORD" ]; then   # with NO_AUTH=1 it is kept, unused, for switching sign-in back on
  [ "${#VTF_PASSWORD}" -ge 8 ] || die "the password needs at least 8 characters"
  case "$VTF_PASSWORD" in *[[:space:]]*|*\"*|*\'*|*\$*|*\`*|*\\*) die "the password can't contain spaces, quotes, \$, \` or backslashes" ;; esac
fi

ENV_FILE="$STATE/server.env"
{
  [ -n "$VTF_PASSWORD" ] && echo "VTF_PASSWORD=$VTF_PASSWORD"
  echo "VTF_NO_AUTH=$NO_AUTH"
  echo "VTF_ACCOUNTS=$ACCOUNTS"
  echo "SITE_ADDRESS=$SITE"
  for k in ANTHROPIC_API_KEY OPENAI_API_KEY CEREBRAS_API_KEY; do
    if [ -n "${!k:-}" ]; then echo "$k=${!k}"; fi
  done
} > "$ENV_FILE"
chmod 600 "$ENV_FILE"

# ------------------------------------------------------------------ upload and start
say "Packaging the app"
BUNDLE="$STATE/kernle.tgz"
tar -C "$ROOT" -czf "$BUNDLE" \
  --exclude=./.git --exclude=./.venv --exclude=./out --exclude=./docs --exclude=./deploy/aws/.state \
  --exclude='*/__pycache__' --exclude=./.pytest_cache --exclude='*.egg-info' --exclude=./.env --exclude='*/audit.html' \
  .
say "Uploading $(du -h "$BUNDLE" | cut -f1)"
scp "${SSH_OPTS[@]}" -q "$BUNDLE" "ubuntu@$IP:/tmp/kernle.tgz"
scp "${SSH_OPTS[@]}" -q "$ENV_FILE" "ubuntu@$IP:/tmp/kernle.env"

say "Building and starting on the server (the first build takes a few minutes)"
ssh "${SSH_OPTS[@]}" "ubuntu@$IP" 'set -e
  find /opt/kernle -mindepth 1 -maxdepth 1 -exec rm -rf {} +
  tar -xzf /tmp/kernle.tgz -C /opt/kernle && rm /tmp/kernle.tgz
  install -m 600 /tmp/kernle.env /opt/kernle/deploy/aws/.env && rm /tmp/kernle.env
  cd /opt/kernle/deploy/aws
  sudo docker compose up -d --build --remove-orphans
  sudo docker image prune -f >/dev/null'

if [ "$SITE" = ":80" ]; then URL="http://$IP"; else URL="https://$SITE"; fi
say "Waiting for $URL"
for i in $(seq 1 40); do
  if curl -fsS --max-time 8 "$URL/healthz" >/dev/null; then break; fi
  [ "$i" = 40 ] && { echo "The site isn't answering yet. Logs: ./deploy/aws/ssh.sh logs"; break; }
  sleep 6
done

cat <<EOF

  Kernle AI is live:  $URL
  $([ "$ACCOUNTS" = 1 ] && echo "Sign up / sign in: each account has its own runs." || { [ "$NO_AUTH" = 1 ] && echo "Open to everyone: no sign-in."; } || echo "Sign in with the password you chose (stored on the server in /opt/kernle/deploy/aws/.env).")

  Update after code changes:  ./deploy/aws/deploy.sh
  Logs:                       ./deploy/aws/ssh.sh logs
  Shell on the server:        ./deploy/aws/ssh.sh
  Stop paying / delete all:   ./deploy/aws/destroy.sh
EOF
