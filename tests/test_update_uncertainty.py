import numpy as np
import pandas as pd
import pytest
from revenue_engine.update_uncertainty import moving_block_bootstrap


def test_moving_block_bootstrap_preserves_pairing_and_mae():
    df=pd.DataFrame({"snapshot_date":pd.date_range("2025-01-03", periods=12, freq="W-FRI"),
                     "actual":[10.0]*12,"model1":[11.0]*12,"model2":[13.0]*12})
    out=moving_block_bootstrap(df,["model1","model2"],"actual",block_size=4,n_boot=100)
    assert np.allclose(out.model1,1.0)
    assert np.allclose(out.model2,3.0)
    assert np.allclose(out.model2-out.model1,2.0)


def test_moving_block_bootstrap_rejects_incomplete_weekly_calendar():
    dates=pd.date_range("2025-01-03",periods=10,freq="W-FRI").delete(4)
    df=pd.DataFrame({"snapshot_date":dates,"actual":[10.0]*9,"pred":[11.0]*9})
    with pytest.raises(ValueError):
        moving_block_bootstrap(df,["pred"],"actual",block_size=3,n_boot=5)
