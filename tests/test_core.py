import unittest,tempfile,pathlib
from src.candidates import merge_candidates
from src.candidates import spread_windows,cluster_fight_events
from src.ranker import decode_response,decode_rank_response,feedback_prompt
from src.subtitles import build_ass
from src.render import pillarbox_crop
from src.ocr import read_text
from src.vision import classify_game

class Core(unittest.TestCase):
    def test_merge(self): self.assertEqual(sorted(merge_candidates([(1,8),(7,20),(40,65)],100,10,52,pad=0)),[[1.0,20.0],[40.0,65.0]])
    def test_peak_spread_covers_whole_timeline(self):
        windows=[{'start':t,'end':t+18,'score':score} for t,score in [(0,.2),(10,.9),(100,.1),(120,.8),(200,.2),(220,.7),(300,.1),(320,.6)]]
        chosen=spread_windows(windows,400,4)
        self.assertEqual([x['start'] for x in chosen],[10,120,220,320])
    def test_fight_bursts_merge_with_context_and_keep_separate_fights(self):
        events=[(100,'shot',.2),(100.1,'shot',.2),(100.2,'shot',.2),(105,'shot',.2),(105.1,'shot',.2),(105.2,'shot',.2),(200,'shot',.2),(200.1,'shot',.2),(200.2,'shot',.2)]
        self.assertEqual(cluster_fight_events(events,300),[[92,117.2],[192,212.2]])
    def test_ocr_fallback(self): self.assertEqual(read_text(None),[])
    def test_json_validate(self):
        x=decode_response('[{"start":1,"end":21,"hook":"Watch this clean clutch","score":80,"catchphrase_id":null}]',40,18,52)
        self.assertEqual(x[0]['score'],80)
        with self.assertRaises(ValueError): decode_response('{oops}',40,18,52)
    def test_ollama_candidate_index_uses_scored_window(self):
        c=[{'start':0,'end':32,'motion':.1,'audio':.1},{'start':128,'end':160,'motion':.9,'audio':.8}]
        r=decode_rank_response('[1]',c,18,52,[])
        self.assertEqual((r[0]['start'],r[0]['end']),(128,160))
    def test_game_detection_filename_hints(self):
        self.assertEqual(classify_game('cod smrs.mp4',100,'http://localhost:11434','missing',[]),'codm')
        self.assertEqual(classify_game('gta6 capture.mp4',100,'http://localhost:11434','missing',[]),'gta6')
    def test_feedback(self): self.assertIn('hold 0.80',feedback_prompt([], 'winner hold 0.80'))
    def test_ass_zones_and_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'a.ass'; build_ass(p,'Watch this clean clutch','Clean play',[{'start':1,'end':2,'text':'early words here'},{'start':2,'end':3,'text':'speech beat here'}],True,.9,True)
            s=p.read_text(encoding='utf-8-sig'); self.assertIn('540,635',s); self.assertNotIn('early words',s); self.assertIn('speech beat',s)
    def test_pillarbox_and_center(self): self.assertEqual(pillarbox_crop(1920,1080,'codm'),(979,470))

if __name__=='__main__': unittest.main()
