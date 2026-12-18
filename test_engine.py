from unittest import TestCase,mock
from pathlib import Path
import tempfile,base64,json,os
import app,provider

class Engine(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        patch=mock.patch.object(app,'jobs',self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.img=provider.data(Path('fixtures/Royal Peshwai/artwork.png'))

    def test_rates(self):
        usage=dict(input_tokens=1000,output_tokens=200,input_tokens_details=dict(cached_tokens=100,cache_write_tokens=200))
        self.assertEqual(provider.cost('gpt-6.2-sol',usage),.00391)
        self.assertEqual(provider.cost('gpt-6.3-astra',usage),.01564)
        for model in list(provider.rates)[2:]:
            self.assertEqual(provider.cost(model,dict(input_tokens=100,output_tokens=200,input_tokens_details=dict(image_tokens=50))),.00665)
            self.assertIsNone(provider.cost(model,None))

    def test_local(self):
        q=dict(action='new',mode='licensed',file=self.img)
        with self.assertRaises(ValueError):app.execute(q)
        job=app.execute(dict(q,rights=True))
        r=dict(id='name',value='श्रद्धा',x=100,y=150,width=230,height=80,size=40,fill='#111111')
        req=dict(id=job['id'],action='clean',regions=[r])
        with self.assertRaises(ValueError):app.execute(req)
        app.execute(dict(id=job['id'],action='approveMaster'))
        with self.assertRaises(ValueError):app.execute(dict(req,regions=[r,r]))
        result=app.execute(req)
        self.assertEqual(result['state'],'proof')
        self.assertEqual(result['costs']['knownUSD'],0)

    @mock.patch.dict(os.environ,OPENAI_API_KEY='dummy',JOB_LIMIT_USD='1',VISION_MODEL='gpt-6.2-sol',IMAGE_MODEL='gpt-image-2.6-flare')
    @mock.patch('provider.send')
    def test_paid(self,send):
        def fake(endpoint,body):
            return dict(usage=dict(input_tokens=100,output_tokens=100),output=[dict(content=[dict(type='output_text',text='{"report":"new brief"}')])],data=[dict(b64_json=self.img.split(',')[1])]),'mock'
        send.side_effect=fake
        j=app.execute(dict(action='new',mode='inspiration',rights=True,file=self.img,brief='test'))
        req=dict(action='generate',id=j['id'],consent=True)
        j=app.execute(req)
        self.assertAlmostEqual(j['costs']['knownUSD'],.0047)
        with self.assertRaises(ValueError):app.execute(req)
        provider.call(self.root/j['id'],'master',[self.root/j['id']/'reference.png'],extra='test\nnew brief')
        self.assertEqual(send.call_count,2)
        endpoint,body=send.call_args.args
        self.assertEqual(endpoint,'images/edits')
        self.assertEqual(body['images'][0]['image_url'],provider.data(self.root/j['id']/'reference.png'))
        self.assertNotIn('base64',json.dumps(j['costs']))
        app.execute(dict(req,action='approveMaster'))
        self.img=provider.data(Path('fixtures/Royal Paithani/artwork.png'))
        retry=dict(req,action='retryMaster',previous=j['revision'],feedback='Keep the panel')
        updated=app.execute(retry)
        self.assertEqual(updated['state'],'review')
        self.assertAlmostEqual(updated['costs']['knownUSD'],.0082)
        self.assertTrue((self.root/j['id']/'versions'/j['revision']/'master.png').exists())
        with self.assertRaises(ValueError):app.execute(retry)
        self.assertEqual(send.call_count,3)
        with mock.patch.dict(os.environ,JOB_LIMIT_USD='.001'):
            with self.assertRaises(ValueError):app.execute(dict(req,action='review'))

    @mock.patch.dict(os.environ,OPENAI_API_KEY='dummy',JOB_LIMIT_USD='1')
    @mock.patch('provider.send')
    def test_certificate_failure(self,send):
        import urllib.error,ssl
        send.side_effect=urllib.error.URLError(ssl.SSLCertVerificationError('certificate failed'))
        j=app.execute(dict(action='new',mode='inspiration',rights=True,file=self.img,brief='test'))
        req=dict(action='generate',id=j['id'],consent=True)
        with self.assertRaisesRegex(ValueError,'before sending'):app.execute(req)
        path=self.root/j['id']/'costs.json'
        self.assertEqual(app.read(path)['calls'][0]['usd'],0)
        send.side_effect=urllib.error.URLError(TimeoutError())
        with self.assertRaises(ValueError):app.execute(req)
        with self.assertRaisesRegex(ValueError,'Reconcile'):app.execute(req)
        self.assertIsNone(app.read(path)['calls'][1]['usd'])
        with self.assertRaises(ValueError):app.execute(dict(req,verifiedNoCharge=True))
        self.assertEqual(send.call_count,3)
        self.assertEqual(app.read(path)['calls'][1]['usd'],0)

    def test_swap_positions(self):
        fields=[dict(id=name,label=name,x=x,y=30,baselineY=30,box=dict(x=x-10,y=10,width=20,height=25),
                     anchor='middle',maxWidth=20,fontSize=18,minFontSize=10)
                for name,x in [('groom',30),('bride',90)]]
        cfg=dict(fields=fields)
        with self.assertRaises(ValueError):
            app.apply_positions(cfg,dict(groom='bride',bride='bride'))
        app.apply_positions(cfg,dict(groom='bride',bride='groom'))
        self.assertEqual([(f['id'],f['x'],f['box']['x']) for f in fields],[('groom',90,80),('bride',30,20)])
