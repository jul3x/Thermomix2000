# Thermomix 2000

SmartHome web server and controller for local central heating systems.

For now handles visualization of measurements from CH341 MODBUS RTU temperature sensors. 

## Usage

Use microcomputer with connection to MODBUS with sensors.
Debian Bookworm with Python 3.11 tested.

1. Load drivers: `modprobe ch341`.
2. Connect RS485-to-USB converter and find its port. Default: `/dev/ttyUSB0`.
3. Install nginx and copy nginx.conf to `/etc/nginx/sites-available/default`.
4. Install requirements.txt using pip and gunicorn using apt.
5. Copy application to `/srv/thermomix`.
6. Provide htpasswd file in `/etc/nginx/` to have basic auth features.
7. Use config_template.py to create config.py with map of devices.
8. Provide dashboard.jpg file in `static` directory with central heating system schema.
9. Serve application (possibly as a daemon) using `gunicorn -k uvicorn.workers.UvicornWorker thermomix.serve:app`
10. Deploy readings logger daemon as `thermomix_logger.service` (`deployment/thermomix_logger.service`).

## Readings history

`thermomix.logger` saves readings of all sensors once a minute (`LOG_INTERVAL`) to SQLite
database (`DB_PATH`, default `thermomix/readings.db`) and removes readings older
than `RETENTION_DAYS` (default 30). Run it from `/srv` with `python3 -m thermomix.logger`.

The web app shows the latest saved readings on the schema and a chart of the history
after clicking on a sensor. Endpoints: `/latest`, `/history/<address>?hours=24`.

## AC Watchdog usage

AC Watchdog is a simple script that checks status of the MODBUS connected relay. 
It notifies operator via SMTP if there is power outage in the house.

1. Install requirements.txt
2. Copy script from `ac_watchdog` to `/srv/ac_watchdog`
3. Fill every needed info in `config.py` using `config_template.py`
4. Deploy daemon as `ac_watchdog.service`
