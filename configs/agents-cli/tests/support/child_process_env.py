import os

# What coverage.py and c8 export so a child process measures
# itself: coverage.py's `patch = subprocess` sets
# COVERAGE_PROCESS_CONFIG, and c8 sets NODE_V8_COVERAGE. Each
# holds a config or a path, never a credential.
COVERAGE_COLLECTOR_VARIABLES = (
    "COVERAGE_PROCESS_CONFIG",
    "COVERAGE_PROCESS_START",
    "COVERAGE_FILE",
    "COVERAGE_RCFILE",
    "NODE_V8_COVERAGE",
)


def with_coverage_collector_variables(private_env):
    """A suite that gives its child a private env, to keep the
    caller's home dir and secrets out, would also drop the
    coverage collector's variables, and the metrics tool would
    read the child's script as 0% covered."""
    collector_variables = {
        name: os.environ[name] for name in COVERAGE_COLLECTOR_VARIABLES if name in os.environ
    }
    return {**collector_variables, **private_env}
