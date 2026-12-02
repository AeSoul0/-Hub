# Backup procedure of the office NAS

The office NAS is a Synology DS920+ with four 8 TB disks in SHR-2.

## Schedule

A local snapshot is taken every night at 01:00 and kept for 30 days.
An encrypted copy goes to the cloud bucket every Sunday at 03:00 and is kept for 12 months.
The yearly archive is written on two external disks in January; one stays in the office safe, the other at the accountant's office.

## Restore test

Every three months someone restores a random folder to a test share and compares the checksums.
The last restore test was done on March 3 and took 47 minutes for 120 GB.

## Who to call

If a disk fails, the NAS beeps and sends an email to the IT inbox.
Spare disks are in the cabinet next to the printer, second shelf.
The encryption passphrase of the cloud copy is in the sealed envelope in the safe, never in a file.
