#!/usr/bin/bash
# On trial, the graphics chip must start and keep answering while the login screen shows (it can be a black screen).
exec "${0%/*}/40-evenkeel-os-still-works.sh" graphics
