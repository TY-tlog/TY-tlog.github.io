#!/usr/bin/env python3
"""Build the website and English CV from content/profile.json."""
import argparse
from datetime import datetime
from html import escape
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STATUSES = {'published': ('Publications', 'Published'), 'accepted': ('Accepted papers', 'Accepted for publication'), 'preprint': ('Preprints', 'Preprint'), 'submitted': ('Submitted manuscripts', 'Submitted manuscript')}


def e(value):
    return escape(str(value), quote=True)


def anchor(url, label):
    return f'<a href="{e(url)}">{e(label)}</a>'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(d):
    def text(value, label, empty=False):
        require(isinstance(value, str) and (empty or value.strip()), f'{label}: expected text')
    def url(value, label):
        text(value, label)
        u = urlsplit(value)
        require(u.scheme == 'https' and bool(u.netloc), f'{label}: use an https:// URL')
    def year(value, label, optional=False):
        require((optional and value is None) or (type(value) is int and 1900 <= value <= 2200), f'{label}: use a year or null')
    for key in ['person', 'people', 'research', 'education', 'affiliations', 'papers']:
        require(key in d, f'Missing {key}')
    p = d['person']
    for key in ['name','initials','role','department','institution','location','email','specialty']:
        text(p[key], f'person.{key}')
    require(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', p['email']), 'person.email: invalid email')
    for key in ['website', 'github']:
        url(p[key], f'person.{key}')
    require('self' not in d['people'], 'people.self is reserved for person.name')
    for key, person in d['people'].items():
        text(person['name'], f'people.{key}.name')
        if person.get('url'): url(person['url'], f'people.{key}.url')
    for key in ['summary','recent_work']:
        text(d['research'][key], f'research.{key}', empty=True)
    require(isinstance(d['research']['interests'], list), 'research.interests must be a list')
    for item in d['research']['interests']: text(item, 'research.interests')
    for key in ['education','affiliations','papers']:
        require(isinstance(d[key], list), f'{key} must be a list')
    for ed in d['education']:
        for key in ['program','institution']: text(ed[key], f'education.{key}')
        text(ed['note'], 'education.note', empty=True)
        year(ed['start_year'], 'education.start_year')
        year(ed['end_year'], 'education.end_year', optional=True)
        require(type(ed['entry_only']) is bool, 'education.entry_only must be true or false')
        require(not ed['entry_only'] or ed['end_year'] is None, 'entry_only entries cannot have an end_year')
        require(ed['end_year'] is None or ed['end_year'] >= ed['start_year'], 'education dates are reversed')
        require(ed['advisor'] is None or ed['advisor'] in d['people'], 'Unknown advisor')
    for aff in d['affiliations']:
        for key in ['role','name','abbreviation','program','program_abbreviation','institution','period']:
            text(aff[key], f'affiliations.{key}', empty=key in ['program','program_abbreviation'])
        url(aff['url'], 'affiliations.url')
    ids = set()
    for paper in d['papers']:
        pid = paper['id']
        require(isinstance(pid,str) and re.fullmatch(r'[a-z][a-z0-9-]*', pid) and pid not in ids, 'Each paper.id must be a unique lowercase slug')
        ids.add(pid)
        text(paper['title'], f'{pid}.title')
        require(paper['status'] in STATUSES, f'{pid}.status: use submitted, preprint, accepted, or published')
        year(paper['year'], f'{pid}.year', optional=True)
        for key in ['venue','doi','summary','abstract']: text(paper[key], f'{pid}.{key}', empty=True)
        require(isinstance(paper['authors'],list) and paper['authors'], f'{pid}: authors required')
        require(len(set(paper['authors'])) == len(paper['authors']), f'{pid}: duplicate authors')
        require(all(a == 'self' or a in d['people'] for a in paper['authors']), f'{pid}: unknown author')
        require(isinstance(paper['equal_contributors'],list) and set(paper['equal_contributors']) <= set(paper['authors']), f'{pid}: invalid equal_contributors')
        if paper['status'] in ['accepted','published']: text(paper['venue'], f'{pid}.venue')
        if paper['status'] == 'published': year(paper['year'], f'{pid}.year')
        if paper['doi']: require(re.fullmatch(r'10\.\d{4,9}/\S+',paper['doi']), f'{pid}.doi: enter the DOI, not its URL')
        require(isinstance(paper['links'],list), f'{pid}.links must be a list')
        for item in paper['links']:
            text(item['label'], f'{pid}.links.label'); url(item['url'], f'{pid}.links.url')


def author_name(d, key):
    return d['person']['name'] if key == 'self' else d['people'][key]['name']


def authors(d, paper, markup=False):
    values=[]
    for key in paper['authors']:
        name=author_name(d,key)
        name=e(name) if markup else name
        if key in paper['equal_contributors']: name+='*'
        if markup and key=='self': name='<b>'+name+'</b>'
        values.append(name)
    return ', '.join(values[:-1])+(', and ' if len(values)>2 else ' and ')+values[-1] if len(values)>1 else values[0]


def citation(paper):
    label=STATUSES[paper['status']][1]
    if paper['venue']: label+=(' in ' if paper['status'] in ['accepted','published'] else ' · ')+paper['venue']
    if paper['year']: label+=f" ({paper['year']})"
    return label+'.'


def period(ed):
    if ed['entry_only']: return f"Admitted {ed['start_year']}"
    return f"{ed['start_year']} - {ed['end_year'] or 'Present'}"


def ordered_papers(d):
    return [(status, [p for p in d['papers'] if p['status']==status]) for status in STATUSES]


def updated_date(data_path):
    try:
        stamp=subprocess.check_output(['git','log','-1','--format=%ct','--',str(data_path)],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
        date=datetime.fromtimestamp(int(stamp),ZoneInfo('Asia/Seoul'))
    except (ValueError, subprocess.SubprocessError):
        date=datetime.now(ZoneInfo('Asia/Seoul'))
    return f'{date:%B} {date.day}, {date.year}', date.year


def search_head(d, papers_page=False):
    p = d['person']
    base = p['website'].rstrip('/') + '/'
    canonical = base + ('publications.html' if papers_page else '')
    title = (p['name'] + ' | Papers' if papers_page else
             p['name'] + ' | Nonlinear Dynamics | ' + p['institution'])
    description = (f"Papers by {p['name']} on nonlinear dynamics, membrane dynamics and machine learning."
                   if papers_page else
                   f"{p['name']}, {p['role']} at {p['institution']}. " + d['research']['summary'])
    person = {'@type': 'Person', '@id': base + '#person', 'name': p['name'],
              'url': base, 'jobTitle': p['role'], 'sameAs': [p['github']],
              'affiliation': [{'@type': 'Organization', 'name': p['institution']}] +
                             [{'@type': 'Organization', 'name': a['name'], 'url': a['url']} for a in d['affiliations']],
              'knowsAbout': d['research']['interests']}
    page = {'@type': 'CollectionPage' if papers_page else 'ProfilePage',
            '@id': canonical + '#webpage', 'url': canonical, 'name': title,
            'description': description, 'inLanguage': 'en',
            'mainEntity': {'@id': base + '#person'}}
    if papers_page:
        page['mainEntity'] = {'@type': 'ItemList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'name': paper['title'],
             'url': canonical + '#' + paper['id']} for i, paper in enumerate(d['papers'])]}
        page['about'] = {'@id': base + '#person'}
    structured = json.dumps({'@context': 'https://schema.org', '@graph': [person, page]}, ensure_ascii=False).replace('<', '\\u003c')
    tags = [f'<title>{e(title)}</title>', f'<meta name="description" content="{e(description)}">',
            f'<meta name="author" content="{e(p["name"])}">',
            '<meta name="robots" content="index, follow">',
            f'<link rel="canonical" href="{e(canonical)}">']
    for key, value in {'og:type': 'website', 'og:site_name': p['name'], 'og:title': title,
                       'og:description': description, 'og:url': canonical, 'og:locale': 'en_US'}.items():
        tags.append(f'<meta property="{key}" content="{e(value)}">')
    token = d.get('seo', {}).get('google_site_verification', '')
    if token:
        tags.append(f'<meta name="google-site-verification" content="{e(token)}">')
    tags.append(f'<script type="application/ld+json">{structured}</script>')
    return '\n'.join(tags)


def render_html(d, date, copyright_year, papers_page=False):
    p=d['person']; r=d['research']; affs=d['affiliations']
    home='index.html' if papers_page else ''
    nav=f'''<a href="{home}#research">Research</a><a href="publications.html"{' aria-current="page"' if papers_page else ''}>Papers</a><a href="{home}#news">News</a><a href="cv.pdf">CV</a><a href="{home}#contact">Contact</a>'''
    sidebar_aff=''.join(f"<br>{e(a['role'])}, {e(a['abbreviation'])}"+(f" ({e(a['program_abbreviation'])})" if a['program_abbreviation'] else '') for a in affs)
    sidebar=f'''<aside class="profile" aria-label="Researcher profile"><div class="profile-monogram" aria-hidden="true">{e(p['initials'])}</div><h1>{e(p['name'])}</h1><p class="bio">{e(p['role'])}<br>{e(p['institution'])}{sidebar_aff}</p><ul class="profile-info"><li><span class="icon" aria-hidden="true">⌖</span>{e(p['location'])}</li><li><span class="icon" aria-hidden="true">✉</span>{anchor('mailto:'+p['email'],'Email')}</li><li><span class="icon" aria-hidden="true">⌘</span>{anchor(p['github'],'GitHub')}</li><li><span class="icon" aria-hidden="true">▤</span>{anchor('cv.pdf','Curriculum vitae (PDF)')}</li></ul></aside>'''
    education=[]
    for ed in d['education']:
        advisor=d['people'].get(ed['advisor'])
        advisor_text=('<br><span class="secondary">Advisor: '+(anchor(advisor['url'],'Prof. '+advisor['name']) if advisor.get('url') else e(advisor['name']))+'</span>') if advisor else ''
        education.append(f"<li><strong>{e(period(ed))}.</strong> {e(ed['program'])}, {e(ed['institution'])}. {e(ed['note'])}{advisor_text}</li>")
    for a in affs:
        education.append(f"<li><strong>{e(a['period'])} affiliation.</strong> {e(a['role'])}, {e(a['name'])} ({e(a['abbreviation'])}), {e(a['institution'])}.</li>")
    if papers_page:
        sections=[]
        for status,papers in ordered_papers(d):
            if not papers: continue
            items=[]
            for paper in papers:
                links=[anchor(x['url'],x['label']) for x in paper['links']]
                if paper['doi']: links.insert(0,anchor('https://doi.org/'+paper['doi'],'DOI: '+paper['doi']))
                abstract=f"<details><summary>Abstract</summary><p>{e(paper['abstract'])}</p></details>" if paper['abstract'] else ''
                equal='<p class="authors">* These authors contributed equally.</p>' if paper['equal_contributors'] else ''
                items.append(f'''<li><article class="paper" id="{e(paper['id'])}"><h4>{e(paper['title'])}</h4><p class="authors">{authors(d,paper,True)}.</p><p class="citation">{e(citation(paper))}</p>{equal}<p>{e(paper['summary'])}</p>{abstract}<p class="paper-links">{' · '.join(links)}</p></article></li>''')
            sections.append(f'<h3 class="publication-category">{STATUSES[status][0]}</h3><ol class="publication-list">'+''.join(items)+'</ol>')
        body='<section aria-labelledby="papers-title"><h2 id="papers-title">Papers</h2>'+(''.join(sections) or '<p>No papers listed.</p>')+'</section>'
    else:
        intros=''.join(f"<p>I am also a {e(a['role'].lower())} at the {anchor(a['url'],a['name']+' ('+a['abbreviation']+')')}, "+(f"a {e(a['program'])} ({e(a['program_abbreviation'])}) at " if a['program'] else '')+e(a['institution'])+'.</p>' for a in affs)
        interests=''.join(f'<li><strong>{e(x)}</strong></li>' for x in r['interests'])
        news=[];brief=[]
        for _,papers in ordered_papers(d):
            for paper in papers:
                title=anchor('publications.html#'+paper['id'],paper['title'])
                news.append(f'<li>{title} — {e(citation(paper))}</li>')
                brief.append(f'<p>{title}<br><span class="secondary">{e(authors(d,paper))}. {e(citation(paper))}</span></p>')
        body=f'''<section id="about"><h2>About me</h2><p>I am <strong>{e(p['name'])}</strong>, a {e(p['role'])} at <strong>{e(p['institution'])}</strong>, specializing in <strong>{e(p['specialty'])}</strong>.</p>{intros}<p>{e(r['summary'])}</p><div id="research" class="research"><p>My research interests include:</p><ul class="interests">{interests}</ul><p>{e(r['recent_work'])}</p></div></section>
<section id="news"><h2>News</h2><ul class="news">{''.join(news[:3])}</ul></section>
<section id="writing"><h2>Papers</h2>{''.join(brief)}<p><a href="publications.html">View paper list and abstracts</a></p></section>
<section id="cv"><h2>Education &amp; affiliation</h2><ul class="experience">{''.join(education)}</ul><p class="cv-note"><a href="cv.pdf">Download CV (PDF)</a> · Updated {date}</p></section>
<section id="contact"><h2>Contact</h2><address>{e(p['name'])}<br>{e(p['department'])}<br>{e(p['institution'])}{''.join('<br>'+e(a['name']) for a in affs)}<br>{e(p['location'])}</address><p>Email: {anchor('mailto:'+p['email'],p['email'])}</p></section>'''
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{search_head(d, papers_page)}<link rel="stylesheet" href="styles.css"></head><body><a class="skip" href="#main">Skip to content</a><header class="masthead" id="top"><nav class="masthead-inner" aria-label="Main navigation"><a class="site-name" href="{home}#about">{e(p['name'])}</a><div class="nav-links">{nav}</div></nav></header><div class="page">{sidebar}<main id="main">{body}</main></div><footer class="footer"><div class="footer-inner"><a href="#top">Back to top</a><p>© {copyright_year} {e(p['name'])}.</p></div></footer></body></html>\n'''


def render_pdf(d, date, path):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, KeepTogether
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    navy=colors.HexColor('#263b50'); muted=colors.HexColor('#5a6672'); line=colors.HexColor('#dce3ea')
    specs={'name':('Times-Roman',28,31,navy,6),'subtitle':('Helvetica',10.5,15,muted,10),'body':('Helvetica',10,15,colors.HexColor('#28313b'),5),'small':('Helvetica',9,13,muted,4),'section':('Helvetica-Bold',10,14,navy,8),'date':('Helvetica',9,15,muted,0)}
    styles={k:ParagraphStyle(k,fontName=v[0],fontSize=v[1],leading=v[2],textColor=v[3],spaceAfter=v[4],spaceBefore=17 if k=='section' else 0,keepWithNext=k=='section') for k,v in specs.items()}
    def P(value,style='body'):return Paragraph(value,styles[style])
    def L(url,label):return f'<a href="{e(url)}" color="#345b7e">{e(label)}</a>'
    def section(label):return P(e(label.upper()),'section')
    def row(label,body):
        t=Table([[P(e(label),'date'),P(body)]],colWidths=[99,A4[0]-199])
        t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0),('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
        return t
    p=d['person'];r=d['research']
    affiliation_lines=''.join('<br/>'+e(a['role']+', '+a['name']+' ('+a['abbreviation']+')') for a in d['affiliations'])
    story=[P(e(p['name']),'name'),P('CURRICULUM VITAE','subtitle'),P(e(p['role']+', '+p['institution'])+affiliation_lines),P(e(p['location'])+' | '+L('mailto:'+p['email'],p['email']),'small'),P(L(p['website'],p['website'].removeprefix('https://').rstrip('/'))+' | '+L(p['github'],p['github'].removeprefix('https://')),'small'),Spacer(1,8),HRFlowable(width='100%',thickness=.7,color=line)]
    if d['education']: story.append(section('Education'))
    for ed in d['education']:
        text=f"<b>{e(ed['program'])}</b><br/>{e(ed['institution'])}"
        if ed['note']:text+='<br/>'+e(ed['note'])
        if ed['advisor']:
            a=d['people'][ed['advisor']];text+='<br/>Advisor: '+(L(a['url'],'Prof. '+a['name']) if a.get('url') else e(a['name']))
        story.append(row(period(ed),text))
    if d['affiliations']:story.append(section('Research affiliation'))
    for a in d['affiliations']:
        text=f"<b>{e(a['role'])}</b><br/>{e(a['name'])} ({e(a['abbreviation'])})<br/>"
        if a['program']:text+=e(a['program']+' ('+a['program_abbreviation']+'), ')
        story.append(row(a['period'],text+e(a['institution'])))
    if r['interests']:story.extend([section('Research interests'),P(e('; '.join(r['interests'])+'.'))])
    for status,papers in ordered_papers(d):
        if not papers: continue
        story.append(section(STATUSES[status][0]))
        for paper in papers:
            story.append(P(authors(d,paper,True)+'.<br/><b>'+e(paper['title'])+'.</b> '+e(citation(paper))))
            if paper['equal_contributors']:story.append(P('* These authors contributed equally.','small'))
            if paper['summary']:story.append(P(e(paper['summary']),'small'))
            links=[L(item['url'],item['label']) for item in paper['links']]
            if paper['doi']:links.insert(0,L('https://doi.org/'+paper['doi'],'DOI: '+paper['doi']))
            if links:story.append(P(' | '.join(links),'small'))
            story.append(Spacer(1,7))
    def footer(c,doc):
        c.saveState();c.setStrokeColor(line);c.setLineWidth(.5);c.line(50,47,A4[0]-50,47);c.setFont('Helvetica',8);c.setFillColor(muted);c.drawString(50,33,'Updated '+date);c.drawRightString(A4[0]-50,33,str(doc.page));c.restoreState()
    doc=SimpleDocTemplate(str(path),pagesize=A4,rightMargin=50,leftMargin=50,topMargin=43,bottomMargin=62,title=p['name']+' - Curriculum Vitae',author=p['name'],invariant=1)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)


def build(data_path, out):
    d=json.loads(data_path.read_text(encoding='utf-8'))
    validate(d)
    date,year=updated_date(data_path)
    out.mkdir(parents=True,exist_ok=True)
    for name,is_papers in [('index.html',False),('publications.html',True)]:
        (out/name).write_text(render_html(d,date,year,is_papers),encoding='utf-8')
    render_pdf(d,date,out/'cv.pdf')
    shutil.copyfile(ROOT/'styles.css',out/'styles.css')
    base = d['person']['website'].rstrip('/') + '/'
    urls = [base, base + 'publications.html', base + 'cv.pdf']
    (out/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
        ''.join('<url><loc>' + e(url) + '</loc></url>' for url in urls) + '</urlset>\n', encoding='utf-8')
    (out/'robots.txt').write_text('User-agent: *\nAllow: /\n\nSitemap: ' + base + 'sitemap.xml\n', encoding='utf-8')
    (out/'.nojekyll').touch()
    return d


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ROOT/'content/profile.json')
    parser.add_argument('--output',type=Path,default=ROOT/'_site')
    args=parser.parse_args()
    try:
        build(args.data.resolve(),args.output.resolve())
    except (ValueError,KeyError,TypeError) as ex:
        raise SystemExit(f'Profile data error: {ex}')
    print(f'Built homepage, papers and CV in {args.output}')
