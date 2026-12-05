#!/bin/bash
# First-boot setup for the EC2 server (Ubuntu 24.04): swap, Docker with the compose plugin, and the app folder.
# deploy.sh waits for /var/lib/cloud/instance/kernle-ready before it uploads the app.
set -euxo pipefail

# 2 GB of swap, so matplotlib, Tesseract and the Docker build fit on a small instance.
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
usermod -aG docker ubuntu

# Security updates install themselves.
apt-get install -y unattended-upgrades

mkdir -p /opt/kernle
chown ubuntu:ubuntu /opt/kernle
touch /var/lib/cloud/instance/kernle-ready
