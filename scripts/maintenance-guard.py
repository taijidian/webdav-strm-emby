#!/usr/bin/env python3
"""Run existing Emby maintenance only when playback and resource checks allow it."""
import argparse
import datetime as dt
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import urllib.request
from zoneinfo import ZoneInfo

BASE = '/opt/strm'
STATE = BASE + '/maintenance-state.json'
JOBS = {
    'sync': ['/bin/bash', BASE + '/sync.sh'],
    'posters': ['/usr/bin/python3', '-u', BASE + '/poster-fill.py'],
    'fanart': ['/bin/bash', BASE + '/fanart-compress.sh'],
}


def log(event, **values):
    stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    print(json.dumps(dict(time=stamp, event=event, **values)), flush=True)


def get_api(path):
    with sqlite3.connect('file:' + BASE + '/emby-config/data/authentication.db?mode=ro', uri=True, timeout=3) as db:
        row = db.execute('SELECT AccessToken FROM Tokens_2 WHERE IsActive=1 ORDER BY Id DESC LIMIT 1').fetchone()
    if not row:
        raise RuntimeError('No existing active Emby authentication token')
    req = urllib.request.Request('http://127.0.0.1:8097/emby' + path,
                                 headers={'X-Emby-Token': row[0]})
    with urllib.request.urlopen(req, timeout=8) as response:
        return json.load(response)


def check(job):
    memory = {}
    with open('/proc/meminfo') as file:
        for line in file:
            key, value = line.split(':', 1)
            memory[key] = int(value.split()[0])
    available = memory.get('MemAvailable', 0) // 1024
    minimum = 384 if job == 'posters' else 256
    if available < minimum:
        return False, 'low_memory', {'available_mb': available, 'minimum_mb': minimum}
    free = shutil.disk_usage(BASE).free
    if free < 3 * 1024 ** 3:
        return False, 'low_disk', {'free_bytes': free}
    load = os.getloadavg()[0]
    if load > max(2, os.cpu_count() or 1):
        return False, 'busy_cpu', {'load_1m': load}
    try:
        sessions = get_api('/Sessions')
        if any(session.get('NowPlayingItem') for session in sessions):
            return False, 'active_playback', {}
        tasks = get_api('/ScheduledTasks')
        running = [task.get('Key') or 'unnamed' for task in tasks if task.get('State') == 'Running']
        if running:
            return False, 'scheduled_task_running', {'task_keys': running}
    except Exception as error:
        # Fail closed: never start expensive work if playback state is unknown.
        return False, 'status_unavailable', {'error_type': type(error).__name__}
    return True, 'ready', {'available_mb': available, 'load_1m': load}


def load_state():
    try:
        with open(STATE) as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def save_state(state):
    path = STATE + '.tmp'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as file:
        json.dump(state, file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(path, STATE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('job', choices=JOBS)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    allowed, reason, detail = check(args.job)
    if args.check:
        log('check', job=args.job, allowed=allowed, reason=reason, **detail)
        return 0
    if not allowed:
        log('skip', job=args.job, reason=reason, **detail)
        return 0
    with open(BASE + '/maintenance.lock', 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log('skip', job=args.job, reason='other_maintenance_running')
            return 0
        # Recheck after obtaining the lock; another task or playback may have started.
        allowed, reason, detail = check(args.job)
        if not allowed:
            log('skip', job=args.job, reason=reason, **detail)
            return 0
        state = load_state()
        day = dt.datetime.now(ZoneInfo('Asia/Hong_Kong')).date().isoformat()
        if args.job == 'sync' and state.get('sync_success_hk_date') == day:
            log('skip', job=args.job, reason='already_succeeded_today')
            return 0
        log('start', job=args.job)
        command = ['/usr/bin/nice', '-n', '15', '/usr/bin/ionice', '-c', '3'] + JOBS[args.job]
        result = subprocess.run(command, cwd=BASE)
        if result.returncode == 0 and args.job == 'sync':
            state['sync_success_hk_date'] = day
            save_state(state)
        log('finish', job=args.job, returncode=result.returncode)
        return result.returncode


if __name__ == '__main__':
    sys.exit(main())
