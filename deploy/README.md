# Deploying BP-BOT on a Linux server (Oracle Cloud Free Tier)

The bot is a long-running process that stays connected to Discord, so it needs
a host that keeps a background process alive 24/7. Oracle Cloud's Always Free
tier provides a VM that qualifies and is free indefinitely.

These steps assume an Ubuntu VM. Adjust the user (`ubuntu`) and paths if yours
differ.

## 1. Create the VM (in the Oracle Cloud console)

1. Sign up at https://www.oracle.com/cloud/free/ (needs a credit card for
   identity verification; the Always Free resources are not charged).
2. Menu -> Compute -> Instances -> Create instance.
3. Image: **Canonical Ubuntu** (22.04 or newer).
4. Shape: an **Always Free-eligible** shape. Either works for this bot:
   - `VM.Standard.A1.Flex` (ARM Ampere) - set 1 OCPU / 6 GB, well within free.
   - `VM.Standard.E2.1.Micro` (x86) - smaller, also fine for this bot.
5. Add your SSH public key (so you can log in). Create the instance.
6. Note the instance's **public IP**.

## 2. Connect

```bash
ssh ubuntu@<PUBLIC_IP>
```

## 3. Install Python and clone the repo

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
git clone https://github.com/nathanzjin/bp-bot.git
cd bp-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 4. Create the .env on the server (never committed)

```bash
cat > .env <<'EOF'
DISCORD_TOKEN=your-real-token
SLEEPER_LEAGUE_ID=1367240831236313088
DISCORD_GUILD_ID=
EOF
chmod 600 .env
```

Leave `DISCORD_GUILD_ID` blank to register commands globally, or set your
server (guild) id for instant registration during testing.

## 5. Smoke test

```bash
.venv/bin/python bot.py
```

You should see `Logged in as ...`. Stop it with Ctrl+C once confirmed.

## 6. Run it 24/7 with systemd

```bash
sudo cp deploy/bp-bot.service /etc/systemd/system/bp-bot.service
# If your user or paths differ from the defaults, edit the copy:
sudo nano /etc/systemd/system/bp-bot.service

sudo systemctl daemon-reload
sudo systemctl enable bp-bot      # start on boot
sudo systemctl start bp-bot       # start now
```

## 7. Operate

```bash
systemctl status bp-bot           # is it running?
journalctl -u bp-bot -f           # live logs
sudo systemctl restart bp-bot     # after pulling new code
```

To deploy updates later:

```bash
cd ~/bp-bot
git pull
.venv/bin/pip install -r requirements.txt   # only if deps changed
sudo systemctl restart bp-bot
```

## Notes

- No inbound ports are needed; the bot makes only outbound connections to
  Discord and Sleeper, so you do not have to open the VM's firewall.
- `Restart=always` means systemd relaunches the bot if it crashes or the VM
  reboots.
