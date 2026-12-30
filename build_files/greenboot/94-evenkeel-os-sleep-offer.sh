#!/usr/bin/bash
# After a good start: offer the sleep test at a login when an update changed what sleep depends on.
systemctl start --no-block evenkeel-os-sleep-offer.service
