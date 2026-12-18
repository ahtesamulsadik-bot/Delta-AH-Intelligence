import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.learning.pipeline import _parse_candidates, process_candidates
class FakeMemory:
  def __init__(self): self.items=[]
  def capture(self, access, **kwargs): self.items.append(kwargs); return kwargs, []
class LearningPipelineTests(unittest.TestCase):
  def test_parser_limits_and_rejects_invalid(self):
    data={"candidates":[{"category":"conversation","content":str(i)} for i in range(10)]}
    self.assertEqual(len(_parse_candidates(json.dumps(data))),8)
    self.assertEqual(_parse_candidates("not json"),[])
  def test_safe_candidates_store_and_review_items_queue(self):
    memory=FakeMemory()
    candidates=[{"category":"conversation","content":"Prefers Bangla.","confidence":0.99,"evidence":"Please answer in Bangla."},{"category":"long_term_personal","content":"Identity detail","confidence":0.99,"evidence":"I am ..."},{"category":"conversation","content":"token=abc123","confidence":0.99,"evidence":"token=abc123"}]
    result=process_candidates(memory,object(),candidates,"conv-1")
    self.assertEqual(result,{"stored":1,"review_required":1,"rejected":1})
    self.assertEqual(memory.items[0]["category"],"conversation")
    self.assertEqual(memory.items[1]["source"]["type"],"learning_review_queue")
if __name__ == "__main__": unittest.main()