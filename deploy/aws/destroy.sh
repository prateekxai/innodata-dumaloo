#!/usr/bin/env bash
# Delete everything deploy.sh created: the server and its disk (with every generated run on it),
# the Elastic IP, the security group and the key pair. Billing for them stops.
#
#   ./deploy/aws/destroy.sh
set -euo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"
export AWS_PROFILE="${AWS_PROFILE:-kernle-ai}"   # the profile set up with `aws login --profile kernle-ai`
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="$HERE/.state"
NAME="${NAME:-kernle-ai}"
REGION="${AWS_REGION:-$(aws configure get region 2>/dev/null | tr -d '\r' || true)}"
REGION="${REGION:-us-east-1}"
load() { [ -f "$STATE/$1" ] && cat "$STATE/$1" || true; }

INSTANCE_ID="$(load instance_id)"; ALLOC_ID="$(load alloc_id)"; SG_ID="$(load sg_id)"
[ -n "$INSTANCE_ID$ALLOC_ID$SG_ID" ] || { echo "Nothing recorded in $STATE: nothing to delete."; exit 0; }

echo "This permanently deletes, in $REGION:"
[ -n "$INSTANCE_ID" ] && echo "  - server $INSTANCE_ID and its disk, including every run generated on it"
[ -n "$ALLOC_ID" ] && echo "  - Elastic IP $(load ip)"
[ -n "$SG_ID" ] && echo "  - security group $SG_ID"
echo "  - key pair $NAME-key"
read -r -p "Type delete to continue: " answer
[ "$answer" = "delete" ] || { echo "Nothing deleted."; exit 1; }

if [ -n "$INSTANCE_ID" ]; then
  aws --region "$REGION" ec2 terminate-instances --instance-ids "$INSTANCE_ID" >/dev/null || true
  echo "Waiting for the server to terminate…"
  aws --region "$REGION" ec2 wait instance-terminated --instance-ids "$INSTANCE_ID" || true
fi
[ -n "$ALLOC_ID" ] && aws --region "$REGION" ec2 release-address --allocation-id "$ALLOC_ID" || true
[ -n "$SG_ID" ] && aws --region "$REGION" ec2 delete-security-group --group-id "$SG_ID" || true
aws --region "$REGION" ec2 delete-key-pair --key-name "$NAME-key" >/dev/null || true
rm -rf "$STATE"
echo "Deleted. Nothing from this deployment is left running or billed."
