import sys

import pandas as pd
from awsglue.utils import getResolvedOptions

# `rows` comes from the state machine, `compute_id` from the job's default arguments
_args = getResolvedOptions(sys.argv, ["JOB_NAME", "compute_id", "rows"])
_rows = int(_args["rows"])
_df = pd.DataFrame({"id": range(1, _rows + 1), "value": [_x * _x for _x in range(1, _rows + 1)]})
print(f"job {_args['JOB_NAME']} (compute {_args['compute_id']}), pandas {pd.__version__}")
print(_df.to_string())
