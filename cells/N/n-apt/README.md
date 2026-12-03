The run uses `sudo`. `sudo` removes `LD_PRELOAD`, so libnosync does not reach `apt-get` or `dpkg`.
The `down.sh` hook removes the packages. The downloaded files stay for the next run.
