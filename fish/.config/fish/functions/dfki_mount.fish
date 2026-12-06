function dfki_mount --description 'Mount DFKI netscratch and home with performance caching'
    # Updated performance flags for better compatibility
    # cache=yes: enables general caching
    # kernel_cache: uses the VFS cache for file data
    # cache_timeout: how many seconds to cache attributes/entries
    set -l opts "allow_other,reconnect,ServerAliveInterval=15,ServerAliveCountMax=3,idmap=user,kernel_cache,cache=yes,cache_timeout=60,attr_timeout=60"

    if not set -q DFKI_USER DFKI_HOST
        echo "DFKI_USER and DFKI_HOST must be set (see vars.fish.example)."
        return 1
    end

    echo "Connecting to dfki vpn..."
    nmcli connection up DFKI-KL

    echo "Mounting netscratch..."
    sshfs $DFKI_USER@$DFKI_HOST:/netscratch/$DFKI_USER/ ~/mnt/netscratch_dir/ -o $opts

    if test $status -eq 0
        echo "Mounting home..."
        sshfs $DFKI_USER@$DFKI_HOST:/home/$DFKI_USER/ ~/mnt/home_dir/ -o $opts $argv
        echo "Successfully mounted DFKI drives."
    else
        echo "Failed to mount netscratch. Check your connection or password."
    end
end
