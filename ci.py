"""Run the local quality checks used by the CI suite."""
import subprocess
import sys

for module in ("tests.test_domain", "tests.test_store", "tests.test_journey", "tests.test_security"):
    subprocess.run([sys.executable, "-B", "-m", "unittest", module], check=True)
