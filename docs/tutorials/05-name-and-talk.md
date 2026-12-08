# 5. Name your devices and talk to them

> 🇫🇷 [Lire en français](05-name-and-talk.fr.md)

1. On the PC: **Devices**, pick a device, **Rename…**. Type a name you would say: `PC1`, `Port USB lampe`,
   `Télé du salon`. Add other names if you use several ("bureau, PC 1").
2. To start a computer by voice, enter its **Wake-on-LAN MAC address** (Windows: `getmac /v`; enable Wake-on-LAN in
   the BIOS and the network adapter settings).
3. Tick **Run on/off orders for this device when I say or type them on my Companion** for the devices you want to
   control from the phone.
4. On the phone, type or say: **"démarre le PC1"**, **"allume le port USB lampe"**, **"éteins la télé du salon"**.
   The line under the orb says what happened: *PC1 : fait*.

Not ticked? The phone still tells you what it understood, and the order waits for you on the PC.
Full rules: [DEVICE_NAMES.md](../DEVICE_NAMES.md).
