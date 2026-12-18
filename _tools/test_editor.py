"""Exercise the distributable skill on synthetic mono media and stereo arrays."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get('SNIFF_SKILL',ROOT/'remove-sniffs'))
sys.path.insert(0,str(SKILL/'scripts'))
import sniffs as editor


class SniffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.source = self.folder/'test file.mp4'
        self.plan = self.folder/'plan.json'
        self.output = self.folder/'clean.mp4'

    @staticmethod
    def sound():
        # Two tonal regions, an isolated noise burst and a 5 ms click.
        sr = 16000
        t = np.arange(3*sr)/sr
        y = np.zeros_like(t)
        for a,b in [(0,.6),(2,2.7)]:
            m=(a<t)&(t<b)
            y[m]=np.sin(2*np.pi*240*t[m])*.25
        y[sr:sr+4000]=np.random.default_rng(9).normal(0,.07,4000)*np.hanning(4000)
        y[sr+8000:sr+8080]=.1
        return y

    def media(self):
        subprocess.run(editor.FF+['-f','lavfi','-i','color=c=black:size=160x90:rate=25:d=3',
                                  '-f','f32le','-ar','16000','-ac','1','-i','-',
                                  '-c:v','libx264','-pix_fmt','yuv420p','-ar','48000',
                                  '-c:a','aac',str(self.source)],
                        input=self.sound().astype('<f4').tobytes(),check=True)

    def run_tool(self, *args, ok=True):
        r = subprocess.run([sys.executable,editor.__file__,*args],text=True,capture_output=True)
        if ok:
            self.assertEqual(r.returncode,0,r.stderr)
        else:
            self.assertNotEqual(r.returncode,0,r.stdout)
        return r

    def test_gain_and_silence(self):
        self.assertFalse(editor.detect(np.zeros(32000)))
        for gain in (1,.1,.01):
            events=editor.detect(self.sound()*gain)
            self.assertEqual(len(events),1)
            self.assertTrue(events[0]['start']<1.06<1.18<events[0]['end'])

    def test_stereo_envelope(self):
        y=np.column_stack((self.sound(),self.sound()*.25))
        z=y.copy()
        editor.soften(z,16000,[(1,1.25)])
        np.testing.assert_array_equal(z[:16001],y[:16001])
        np.testing.assert_array_equal(z[19999:],y[19999:])
        np.testing.assert_allclose(z[16200:19800],.001*y[16200:19800],rtol=.00002)
        editor.soften(z,16000,[(1,1.25)],.7)
        np.testing.assert_array_equal(z[16200:19800],0)
        with self.assertRaises(ValueError):
            editor.soften(z,16000,[(1,1.25)],1.2)

    def test_rejection(self):
        self.source.write_bytes(b'sample')
        for events in [[],[(0,3)],[(1.5,1.2)],[(.5,.9),(.88,1.1)],[(0,.01)],[(1,float('nan'))]]:
            plan=dict(sha256=editor.digest(self.source),events=[
                dict(action='remove',start=a,end=b) for a,b in events])
            with self.assertRaises(ValueError):
                editor.decisions(plan,self.source,3.)
        with self.assertRaisesRegex(ValueError,'different source'):
            editor.decisions(dict(sha256='bad',events=[]),self.source,3.)

    def test_real_mux(self):
        self.media()
        wav=self.folder/'reel.wav'
        self.run_tool('scan',self.source,'--plan',self.plan,'--reel',wav)
        plan=json.loads(self.plan.read_text())
        self.assertTrue(wav.stat().st_size>44)
        self.assertEqual(len(plan['events']),1)
        cmd=['render',self.source,'--plan',self.plan,'-o',self.output]
        self.assertIn('Review event',self.run_tool(*cmd,ok=False).stderr)
        self.assertFalse(self.output.exists())
        plan['events'][0]['action']='remove'
        self.plan.write_text(json.dumps(plan))
        info=json.loads(self.run_tool(*cmd,'--room','.66').stdout)
        self.assertEqual(info['frames'],75)
        self.assertAlmostEqual(info['video_s'],3)
        self.assertEqual(editor.streams(self.output)[1]['channels'],1)
        sha=editor.digest(self.output)
        self.assertIn('Already exists',self.run_tool(*cmd,ok=False).stderr)
        self.assertEqual(editor.digest(self.output),sha)
        cmd[-1]=self.folder/'tight.mp4'
        info=json.loads(self.run_tool(*cmd,'--mode','tighten').stdout)
        self.assertLess(info['frames'],75)
        self.assertLess(abs(info['audio_s']-info['video_s']),.025)


if __name__=='__main__':
    unittest.main(verbosity=2)
