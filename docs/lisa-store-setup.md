# Lisa Store: setting up LisaEm to browse and mount software

Lisa Store is a Lisa Office System tool that lists the Lisa software catalog (https://lisa.wottle.com), shows
each program's details, and mounts its disk image in the floppy drive with one click. Install the program from
the mounted diskette by dragging it to the ProFile, as usual. Lisa Store is not public yet; the catalog is.

The steps below set up LisaEm for it. They apply to the Lisa Mini Pi and the Lisa Slim, which run the same
LisaEm.

## What you need
- A LisaEm with the FujiNet **media device** (`M:`). It is in the `pi-fuji-media` branch of
  `wottle/lisaem` (the Pi fixes plus the FujiNet work; `provision.sh` builds it), and on its own in the
  `fuji-media` branch. It is not in `arcanebyte/lisaem`. Without it, Lisa Store still lists and describes
  programs, but mounting shows "No disk-mount firmware on this FujiNet".
- A network connection on the Pi (the catalog and the disk images come from the internet; images must be
  `https`, at most 1 MB).
- The Lisa Store diskette image and a working Office System 3.0 install.

## 1. Connect the FujiNet to Serial B
In LisaEm: Preferences > Serial B > **FujiNet**. In `~/lisaem.conf` that is:

    [serialb]
    connectb=FujiNet

(`provision.sh` leaves both serial ports empty.)

## 2. Set the serial number to all zeros
Many Lisa diskettes carry a serial-number stamp. If LisaEm's serial number is anything else, a popup outside
the emulator ("serialized for a different Lisa") appears when such a diskette is mounted. Set it to the LisaEm
default, all zeros, in Preferences > Serial number, or with LisaEm closed in `~/lisaem.conf`:

    serialnumber=ff000000000000ff0000000000000000

`provision.sh` already writes this value into a new config. If you use a disk image that was set up on
another serial number and see "Error 10738" at boot, see `../software/lisa-pi-launcher/SETUP.md` (search for 10738) for that case.
Changing the setting does not require reinstalling the Office System.

## 3. Disk image cache
Mounted images are saved in `~/.lisaem-fujinet/fujinet-media` on Linux (the newest 20 are kept). On Linux
`~/.lisaem` is LisaEm's settings file, so earlier `fuji-media` builds that tried to make a folder with that
name failed with "Directory '/home/<user>/.lisaem' couldn't be created (error 17: File exists)" and Lisa Store
said "The diskette could not be put in the drive". Use a build from after 2026-11-28.

## 4. Use it
1. Put the Lisa Store diskette in the drive, drag Lisa Store to the ProFile, eject it.
2. Open Lisa Store. Pick a category (drop-down) or scroll the list, select a program and read the details.
3. Click Mount. The disk image downloads and appears on the desktop. By default Lisa Store then sets itself
   aside (File > Set Aside After Mounting turns that off).
4. Drag the tool from the mounted diskette to the ProFile.

If a diskette is already in the drive, Lisa Store asks to eject it. The Lisa 2 software ignores the
emulator's eject request, so it then says "Diskette couldn't be ejected. Please eject manually." Use
Housekeeping > Eject Micro Diskette; the mount then continues by itself.

## Troubleshooting
- "No disk-mount firmware on this FujiNet": the LisaEm build has no `M:` device.
- "The catalog is empty" or "FujiNet did not answer": Serial B is not set to FujiNet, or there is no network.
- The catalog can take up to a minute to show a change made on the website (it is cached for 60 seconds).
