# Default application listener; Nginx uses its separate tunnel-origin port.
bind = "127.0.0.1:8002"
wsgi_app = "wsgi:app"
# systemd/ATS manages this process; avoid writes to a protected home directory.
control_socket_disable = True
