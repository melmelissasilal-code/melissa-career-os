"""Install in 00_CENTRAL_DE_COMANDO/EXECUTION after backing up the original."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root), 'sync'], check=False).returncode)
