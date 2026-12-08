#!/bin/bash
# launchd (com.nbaprops.pregame) runs this every 15 minutes; it starts the primary pregame run once a day,
# one hour before the day's first tip (nbaprops/app/firsttip.py).
# caffeinate holds the Mac awake (idle sleep; system sleep on power) until the tick and any run it starts finish.
cd /Users/sambucks/Documents/BettingProsAPI || exit 1
mkdir -p logs
/usr/bin/caffeinate -i -s /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m nbaprops.app.firsttip >> logs/firsttip.log 2>&1
