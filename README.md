To use these, you must install Python on your computer. Then, you must install the libraries "requests" and "pyscard". The commands for this are below:

  Linux: py -m pip install requests pyscard

You will need to edit the files to point to your home assistant instance and make sure Spoolman is listening to the correct port.

RFID Maker.py will wipe the current RFID sticker, then write it based on the spool you select from Spoolman in Home Assistant.

RFID Reader.py allows reading the data on a RFID sticker to analyze.

RFID Wiper.py simply wipes the data from the RFID to prepare for recoding.

RFID Writer Test.py tests to make sure your RFID writing device is functioning properly.
