# Set up TellyTale on a Raspberry Pi

This guide starts with a Raspberry Pi 4 or 5 and a blank microSD card. No
previous Linux or Docker experience is needed. You will install the Pi's
operating system, then start the ready-made TellyTale container. A container is
a packaged application that runs using Docker.

You can set up the Pi with a monitor and keyboard, or **headless**, meaning
you control it from another computer without attaching a screen to the Pi.
The Pi needs to stay powered on to record TV activity.

## What you need

- A Raspberry Pi 4 or 5, with a suitable power supply.
- A microSD card (at least 16 GB recommended) and a card reader.
- Another computer with internet access to prepare the card. For headless
  setup, you will also use this computer to control the Pi.
- A home network with internet access. Connect the Pi and the TV to the same
  network; Ethernet is recommended for reliability, but Wi-Fi also works.
- A Fire OS / Android TV device that supports network ADB debugging and its
  remote control.
- For the monitor-and-keyboard route: a monitor, a compatible HDMI cable, and
  a USB keyboard for the Pi.

**Keep this setup on a trusted home network.** ADB debugging can give someone
on your network extensive access to the TV. Do not expose the TV's ADB port
(5555), the Pi's SSH port (22), or TellyTale's port (8080) to the internet.

## 1. Put Raspberry Pi OS on the card

1. On your other computer, download and install
   [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
2. Insert the microSD card into that computer and open Imager.
3. Choose your Pi model, then choose **Raspberry Pi OS (64-bit)** with a
   desktop. Do not choose a 32-bit OS: the TellyTale image used here requires
   64-bit ARM. Select the microSD card as the storage device.
4. In Imager's OS customization settings, set:
   - A hostname, for example `tellypi`. This is the Pi's network name.
   - A username and a strong password. Write them down somewhere safe; the
     username is not automatically `pi`.
   - Your Wi-Fi network name, password, and country if using Wi-Fi. Skip
     Wi-Fi if using an Ethernet cable.
   - Your time zone and keyboard layout.
   - For headless setup, enable **SSH** and choose **password authentication**.
     SSH lets you open a terminal on the Pi from your other computer.
5. Apply the settings and write the card. **Everything already on the selected
   card will be erased**, so check that you selected the correct device.
   Wait for writing and verification to finish, then safely eject the card.

Imager's screen names can vary by version. See the
[official Imager guide](https://www.raspberrypi.com/documentation/computers/imager.html)
if you need help finding these settings.

## 2. Start and access the Pi

Insert the card into the Pi. Connect Ethernet if you are using it. For the
monitor route, also connect the monitor and keyboard. Connect the power supply
last and allow a few minutes for the first boot.

### With a monitor and keyboard

Sign in if asked, using the username and password you chose in Imager. Open
**Terminal** from the desktop menu. Continue at step 3 in that terminal.

### Headless, from another computer

Connect your computer to the same home network as the Pi. Open PowerShell on
Windows, or Terminal on macOS or Linux. Run the following, replacing
`YOUR_USERNAME` with the username you chose and `tellypi` if you chose a
different hostname:

```text
ssh YOUR_USERNAME@tellypi.local
```

The first time you connect, SSH asks whether to trust the Pi's host key. Check
the fingerprint on the Pi if you can; accept it only if you trust the network
and the device. Enter the Pi password when prompted. Nothing appears while you
type the password; press Enter when finished.

If `tellypi.local` cannot be found, look in your router's connected-device list
for the Pi's IP address, then use `ssh YOUR_USERNAME@PI_IP` with that address
instead. Router menus vary; consult your router's instructions if needed.
After signing in, continue at step 3 in the SSH terminal.

## 3. Check the Pi and install Docker

**Run the remaining commands on the Pi**: either in its desktop terminal or
in the SSH session. Enter each command separately and wait for it to finish.
If a command reports an error, stop and resolve it before continuing. `sudo`
asks to run a command as an administrator; if asked, enter your Pi password
(the characters will not be shown). If asked to continue installing, type
`y` and press Enter.

First, check the architecture and operating system:

```bash
dpkg --print-architecture
```

This must print `arm64`. If it does not, return to step 1 and select the
64-bit OS.

```bash
cat /etc/os-release
```

Find `VERSION_CODENAME`. Docker's instructions currently support `bookworm`
and `trixie` for 64-bit Raspberry Pi OS. If yours is different, stop and check
the [Docker Debian installation instructions](https://docs.docker.com/engine/install/debian/)
for supported releases before continuing. These steps assume a fresh OS; for
an existing Docker installation, follow Docker's instructions for conflicting
packages instead.

Update the package list and install the tools needed to add Docker's official
software source:

```bash
sudo apt update
```

```bash
sudo apt install ca-certificates curl
```

```bash
sudo install -m 0755 -d /etc/apt/keyrings
```

```bash
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
```

```bash
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

Add Docker's repository, then refresh the package list:

```bash
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list
```

```bash
sudo apt update
```

Install Docker and test it:

```bash
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

```bash
sudo docker run hello-world
```

Docker downloads a small test image. A message beginning **Hello from Docker!**
means it worked. If Docker is not running, try `sudo systemctl start docker`
and repeat the test.

## 4. Prepare the TV

1. On the TV, open **Settings → My Fire TV → About** and select the device
   name seven times to enable Developer Options. Menu names can vary by device.
2. Open **Settings → My Fire TV → Developer Options** and turn on **ADB
   debugging**.
3. Find the TV's IP address in its network settings or your router's device
   list. It looks like `192.168.1.50`. This is the **TV's** address, not the
   Pi's. If possible, reserve that address in your router so it does not change.
4. Leave the TV switched on for the first connection.

## 5. Start TellyTale

The following command runs the prebuilt image, so you do not need to download
the project or build it yourself. In your Pi terminal, replace `192.168.1.50`
with **your TV's IP address**. Change `Europe/Vienna` to your own time zone
if needed, for example `America/New_York`. Then run the command as one line:

```bash
sudo docker run -d --name tellytale --restart unless-stopped -p 8080:8080 -e TV_IP=192.168.1.50 -e TZ=Europe/Vienna -v tellytale-data:/data -v tellytale-adbkeys:/root/.android ghcr.io/danielsiegl/tellytale:latest
```

The first download may take a little while. A long string of letters and
numbers means Docker created the container. The named volumes preserve the
history and TV authorization key when the container is recreated. The restart
setting starts TellyTale again after the Pi restarts.

On the TV, accept **Allow USB debugging?**, select **Always allow from this
computer**, and choose **OK**. Despite the wording, this is the network
connection from the Pi.

Find the **Pi's** IP address by running this on the Pi:

```bash
hostname -I
```

Use the address for your home network, for example `192.168.1.25` (there may
be more than one address). On a phone or computer connected to the same
network, open a web browser and visit `http://192.168.1.25:8080`, replacing
the example with the Pi's actual IP address. You should see the TellyTale
dashboard and its connection status. The Pi must remain on for logging to work.

## Basic troubleshooting

- **Cannot connect over SSH:** Check the Pi is powered on, SSH was enabled in
  Imager, and the Pi and computer are on the same network. Try the Pi's IP
  address instead of its `.local` name. Check Wi-Fi credentials or use Ethernet.
- **Docker commands fail:** Read the error, check the Pi's internet connection,
  and make sure you used `sudo`. Run `sudo systemctl start docker` if the
  Docker service is stopped, then retry `sudo docker run hello-world`.
- **Image download says access denied:** The package may be private. Sign in
  using `sudo docker login ghcr.io` with credentials that can read it.
- **No TV authorization prompt or status is unauthorized:** Make sure the TV
  is on, ADB debugging is enabled, and the TV IP in the command is correct.
  Look for the prompt on the TV and accept it. Check the application log with
  `sudo docker logs tellytale`. If you entered the wrong TV IP, remove the
  container created by this guide with `sudo docker rm -f tellytale`, then
  repeat the command in step 5 with the correct address. This removes the
  container, not its named volumes, so its history and authorization key remain.
- **Dashboard does not open:** Confirm the Pi's address with `hostname -I`,
  use `http://` and port `8080`, and check that the phone or computer is on
  the same network. Run `sudo docker ps` and look for `tellytale`; check
  `sudo docker logs tellytale` for errors.
- **TV is shown as OFF or unreachable:** Check the TV IP and network, and
  ensure ADB debugging remains enabled. Deep standby can make the TV
  unreachable; TellyTale treats an unreachable TV as OFF.
- **Container name or port already in use:** This guide starts one container
  named `tellytale` on port 8080. Do not start it alongside another TellyTale
  container using the same name or port.

For more details, see the [main README](README.md).
