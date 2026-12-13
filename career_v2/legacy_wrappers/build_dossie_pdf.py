"""Install in EXECUTION; usage: python build_dossie_pdf.py --empresa empresa."""
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    cli = root.parent / 'melissa-career-os-repo' / 'career_v2' / 'career_os.py'
    raise SystemExit(subprocess.run([sys.executable, str(cli), '--root', str(root),
                                    'build-dossie', *sys.argv[1:]], check=False).returncode)
