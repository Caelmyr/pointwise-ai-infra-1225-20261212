import base64,unittest
from csvflow.fixtures import sample_stream
from csvflow.http_api import handle_api
from csvflow.replay import replay_probe
from csvflow.workbench import Workbench,demo_payload
class TestWorkbench(unittest.TestCase):
    def test_clean_demo(self):
        with Workbench() as w:
            p=demo_payload(w);self.assertTrue(p["clean"]["published"]);self.assertEqual(p["clean"]["lease_rows"],["R1","R2","R3"])
    def test_bad_demo_withheld(self):
        with Workbench() as w:
            p=demo_payload(w);self.assertTrue(p["bad"]["withheld"]);self.assertEqual(p["bad"]["faults"][0]["reason"],"invalid-row")
    def test_http_health_and_routes(self):
        with Workbench() as w:
            st,h=handle_api(w,"GET","/healthz");_,r=handle_api(w,"GET","/routes");self.assertEqual(st,200);self.assertGreaterEqual(len(r["routes"]),5)
    def test_http_bytewise(self):
        with Workbench() as w:
            handle_api(w,"POST","/v1/streams/start",{"session_id":"h"})
            _,x=handle_api(w,"POST","/v1/streams/chunk",{"session_id":"h","data_b64":base64.b64encode(sample_stream(False)).decode(),"chunk_width":1})
            self.assertEqual(len(x["inserted"]),3)
    def test_replay(self):self.assertTrue(replay_probe()["all_checks"])

