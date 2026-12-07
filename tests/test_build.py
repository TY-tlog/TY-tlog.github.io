import copy
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import urlsplit, unquote
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from build import ROOT, build, validate


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(); self.ids=[]; self.links=[]; self.text=[]; self.feed(text)
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if 'id' in a: self.ids.append(a['id'])
        if 'href' in a: self.links.append(a['href'])
    def handle_data(self, value): self.text.append(value)


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((ROOT/'content/profile.json').read_text())
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.output=self.root/'site'

    def generate(self):
        source=self.root/'profile.json';source.write_text(json.dumps(self.data))
        build(source,self.output)
        pages={name:Page((self.output/name).read_text()) for name in ['index.html','publications.html']}
        pdf=PdfReader(self.output/'cv.pdf')
        return pages, '\n'.join(p.extract_text() for p in pdf.pages), pdf

    def test_current_profile_and_cross_page_links(self):
        pages,text,pdf=self.generate()
        self.assertEqual(len(pdf.pages),1)
        self.assertIn('Admitted 2012',text)
        self.assertIn('2019 - Present',text)
        self.assertIn('Submitted manuscript',text)
        for page in pages.values():
            self.assertEqual(len(page.ids),len(set(page.ids)))
            visible=' '.join(page.text)
            self.assertNotIn('Your photo',visible)
            for link in page.links:
                u=urlsplit(link)
                if u.scheme:continue
                target=unquote(u.path) or next(k for k,v in pages.items() if v is page)
                self.assertTrue((self.output/target).is_file(),link)
                if u.fragment:self.assertIn(u.fragment,pages[target].ids,link)
        self.assertEqual(pages['index.html'].links.count('cv.pdf'),3)
        self.assertIn('https://github.com/TY-tlog/PLB-NGRC',pages['publications.html'].links)

    def test_edits_flow_to_both_web_pages_and_cv(self):
        self.data['education'][0]['note']='Research visit completed in Example City.'
        self.data['person']['name']='Example Researcher'
        p=self.data['papers'][0]
        p.update(title='Dynamics & Learning <a study>',status='published',venue='Example Journal',year=2027,doi='10.1234/example.1')
        pages,text,pdf=self.generate()
        for name,page in pages.items():
            self.assertIn('Example Researcher',' '.join(page.text))
            self.assertIn(p['title'],' '.join(page.text))
            self.assertIn('Published in Example Journal (2027).',' '.join(page.text))
            self.assertNotIn('Submitted manuscript',' '.join(page.text))
            self.assertNotIn('<a study>',(self.output/name).read_text())
        self.assertIn(p['title'],text)
        self.assertIn('Published in Example Journal (2027).',text)
        self.assertIn(self.data['education'][0]['note'],text)
        self.assertIn(self.data['education'][0]['note'],' '.join(pages['index.html'].text))
        self.assertIn('https://doi.org/10.1234/example.1',pages['publications.html'].links)
        pdf_links=[str(a.get_object().get('/A',{}).get('/URI','')) for page in pdf.pages for a in page.get('/Annots',[])]
        self.assertIn('https://doi.org/10.1234/example.1',pdf_links)

    def test_multiple_statuses_and_pdf_pagination(self):
        original=copy.deepcopy(self.data['papers'][0]); self.data['papers']=[]
        for i in range(12):
            p=copy.deepcopy(original);p['id']=f'paper-{i}';p['title']=f'Example research paper {i}'
            p['status']=['accepted','preprint','submitted','published'][i%4]
            if p['status'] in ['accepted','published']:p['venue']='Example Journal'
            if p['status']=='published':p['year']=2027
            self.data['papers'].append(p)
        pages,text,pdf=self.generate()
        self.assertGreater(len(pdf.pages),1)
        for p in self.data['papers']:
            self.assertIn(p['title'],text)
            self.assertIn(p['title'],' '.join(pages['publications.html'].text))
        for heading in ['Publications','Accepted papers','Preprints','Submitted manuscripts']:
            self.assertIn(heading,' '.join(pages['publications.html'].text))

    def test_search_metadata_and_sitemap_follow_profile(self):
        import re
        import xml.etree.ElementTree as ET
        self.data['person'].update(name='Example <Researcher>', website='https://example.org/lab/')
        self.data['seo'] = {'google_site_verification': 'example-verification-token'}
        self.generate()
        for filename, suffix in [('index.html', ''), ('publications.html', 'publications.html')]:
            html = (self.output/filename).read_text()
            canonical = 'https://example.org/lab/' + suffix
            self.assertIn(f'<link rel="canonical" href="{canonical}">', html)
            self.assertIn('name="google-site-verification" content="example-verification-token"', html)
            data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html).group(1))
            self.assertEqual(data['@graph'][0]['name'], 'Example <Researcher>')
            self.assertEqual(data['@graph'][1]['url'], canonical)
            self.assertNotIn('<Researcher>', html)
        root = ET.parse(self.output/'sitemap.xml').getroot()
        urls = [el.text for el in root.iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        self.assertEqual(urls, ['https://example.org/lab/', 'https://example.org/lab/publications.html', 'https://example.org/lab/cv.pdf'])
        self.assertIn('Sitemap: https://example.org/lab/sitemap.xml', (self.output/'robots.txt').read_text())

    def test_invalid_profile_does_not_overwrite_existing_files(self):
        self.generate()
        before=(self.output/'index.html').read_bytes()
        self.data['papers'][0]['status']='publised'
        with self.assertRaises(ValueError):self.generate()
        self.assertEqual(before,(self.output/'index.html').read_bytes())
        self.data['papers'][0]['status']='published'
        with self.assertRaises(ValueError):validate(self.data)  # venue and year missing
        self.data['papers'][0]['status']='submitted'
        self.data['papers'][0]['links'][0]['url']='javascript:alert(1)'
        with self.assertRaises(ValueError):validate(self.data)


if __name__=='__main__':unittest.main()
