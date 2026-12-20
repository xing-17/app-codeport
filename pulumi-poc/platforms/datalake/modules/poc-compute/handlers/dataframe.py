import os

import pandas as pd


def handler(event, context):
    _id = int(os.environ["COMPUTE_ID"])
    _df = pd.DataFrame({"id": range(1, 4), "value": [_x * _id for _x in range(1, 4)]})
    print(_df.to_string())
    print(f"pandas {pd.__version__}")
    return {"id": _id, "rows": len(_df)}
