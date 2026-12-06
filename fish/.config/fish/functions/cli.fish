function cli --wraps='distrobox enter cli -- fish' --description 'alias cli=distrobox enter cli -- fish'
    distrobox enter cli -- fish $argv
end
