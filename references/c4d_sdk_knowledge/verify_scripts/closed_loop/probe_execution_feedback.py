import sys
import time


print("PROBE_STDOUT")
print("PROBE_STDERR", file=sys.stderr)
time.sleep(0.05)
raise NameError("intentional_execution_feedback_probe")
