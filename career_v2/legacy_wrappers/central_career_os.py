"""Install as MELISSA_CAREER_OS/00_CENTRAL_DE_COMANDO/career_os.py after backup."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    arguments = sys.argv[1:] or ['status']
    if arguments[0] == 'build':
        arguments[0] = 'sync'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root), *arguments], check=False).returncode)
