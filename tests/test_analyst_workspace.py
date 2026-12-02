import http.client
import json
import re
import threading

import pytest
from revenue_engine.analyst_workspace import dispatch, make_server, render_page
from revenue_engine.grounded_query import Analyst
from datetime import date


def fixture():
    rows=[dict(opportunity_id="a",account_id="x",owner_id="u",market="Qatar",status="open",
               amount_minor_units=10001,forecast_category="Commit",opportunity_type="New Customer",close_date=date(2026,12,3))]
    return Analyst({"as_of":"2026-12-02","currency":"USD"},
        {"open_pipeline_minor_units":10001,"status_counts":{"open":1}},rows,
        {"a":{"probability":"50","next_step_present":False}})


def test_dispatch():
    a=fixture()
    assert dispatch(a,{"question":"What is our open pipeline?"})["metrics"]["amount_minor_units"]==10001
    assert dispatch(a,{"question":"What is last week's revenue?"})["status"]=="unavailable"
    assert dispatch(a,{"query":{"metric":"review_queue","priority":"high"}})["metrics"]["count"]==1
    with pytest.raises(ValueError):
        dispatch(a,{"query":{"metric":"open_pipeline","sql":"SELECT *"}})
    with pytest.raises(ValueError):
        dispatch(a,{"question":" "})


def test_local_server_and_origin_token():
    with make_server(fixture(),0) as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        port=server.server_port
        try:
            def request(method,path,body=None,headers=None):
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                try:
                    conn.request(method,path,body=body,headers=headers or {})
                    r=conn.getresponse()
                    return r.status,r.read().decode()
                finally:
                    conn.close()
            status,page=request("GET","/")
            assert status==200
            config=json.loads(page.split('<script type="application/json" id="config">',1)[1].split("</script>",1)[0])
            h={"Content-Type":"application/json","Origin":f"http://127.0.0.1:{port}","X-Analyst-Token":config["token"]}
            body=json.dumps({"question":"What is our open pipeline?"})
            status,out=request("POST","/ask",body,h)
            assert status==200 and json.loads(out)["metrics"]["amount_minor_units"]==10001
            assert request("POST","/ask",body,{**h,"Origin":"https://example.com"})[0]==403
            assert request("POST","/ask",body,{**h,"X-Analyst-Token":"bad"})[0]==403
            assert request("GET","/",headers={"Host":"example.com"})[0]==403
            assert request("GET","/unknown")[0]==404
            assert request("POST","/ask",json.dumps({"query":{"metric":"write"}}),h)[0]==400
        finally:
            server.shutdown()
            worker.join(timeout=5)
