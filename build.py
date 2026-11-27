#!/usr/bin/env python3
"""Turn a PostgreSQL dump (pg_dump, COPY format) into clean JSON collections for the static dashboard.
Usage:  python build.py path/to/backup.sql          (exact data incl. emails/phones/addresses)
        python build.py path/to/backup.sql --mask   (hides emails/phones - safer for public hosting)
Passwords, OTPs, sessions, PAN/Aadhaar and bank account numbers are never exported."""
import re, json, sys, os, collections
from datetime import datetime, timezone

SRC = next((a for a in sys.argv[1:] if not a.startswith('--')), 'inf_db_backup.sql')
MASK = '--mask' in sys.argv   # default: exact data. --mask hides emails/phones (use for public hosting)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')

# ---------- 1. parse dump ----------
txt = open(SRC, encoding='utf8').read()
ESC = {'t': '\t', 'n': '\n', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v', '\\': '\\'}
def unesc(s):
    if s == '\\N': return None
    if '\\' not in s: return s
    o, i = [], 0
    while i < len(s):
        if s[i] == '\\' and i + 1 < len(s): o.append(ESC.get(s[i+1], s[i+1])); i += 2
        else: o.append(s[i]); i += 1
    return ''.join(o)
T = {}
for m in re.finditer(r'^COPY public\.("?\w+"?) \(([^)]*)\) FROM stdin;\n(.*?)^\\\.$', txt, re.S | re.M):
    cols = [c.strip().strip('"') for c in m.group(2).split(',')]
    T[m.group(1).strip('"')] = [dict(zip(cols, map(unesc, l.split('\t')))) for l in m.group(3).split('\n') if l]
G = lambda t: T.get(t, [])

# ---------- 2. cleaning helpers ----------
def txt_(v):
    if v is None: return None
    v = str(v).strip()
    return None if v.lower() in ('', 'na', 'n/a', 'null', 'none', '0', '[object object]') else v
def num(v):
    v = txt_(v) if v != '0' else '0'
    if v is None: return None
    m = re.fullmatch(r'([\d.,]+)\s*([kKmMlL]?)', v.replace(' ', ''))
    if not m: return None
    try: n = float(m.group(1).replace(',', ''))
    except ValueError: return None
    return int(round(n * {'': 1, 'k': 1e3, 'm': 1e6, 'l': 1e5}[m.group(2).lower()]))
def dt(v): return v[:19].replace('T', ' ').replace('+00', '') if v else None
def day(v): return v[:10] if v else None
def js(v, default=None):
    try: return json.loads(v) if v else default
    except Exception: return default
def pg_arr(v):
    if not v or v in ('{}',): return []
    return [x.strip('"').strip() for x in re.findall(r'"[^"]*"|[^,{}]+', v)]
def cap(s): return s.title() if s else s
def active(v): return 'active' if str(v) == '1' else 'inactive'
def mk_email(e):
    if not MASK or not e or '@' not in e: return e
    a, d = e.split('@', 1); return a[:1] + '***@' + d
def mk_phone(p):
    if not MASK or not p: return p
    return '*' * max(len(p) - 3, 0) + p[-3:]
PLAT = {'linkdin': 'linkedin', 'insta': 'instagram', 'yt': 'youtube'}
plat = lambda s: PLAT.get((s or '').strip().lower(), (s or '').strip().lower()) or None

# ---------- 3. lookups ----------
pin = {}
for r in G('PinCodeDetails'): pin.setdefault(r['pincode'], (cap(r['districtName']), cap(r['stateName'])))
state = {r['id']: cap(r['name']) for r in G('state_details')}
cat_names = [r['name'] for r in G('categories')]
dsg = {r['id']: r['name'] for r in G('RolesDesignation')}
perm = {r['id']: r['name'] for r in G('RolesPermission')}
addr = {r['user_id_id']: r for r in G('address_details')}
socials = collections.defaultdict(list)
for r in G('influencer_social_networks'): socials[r['influencer_id_id']].append(r)
kyc = {r['user_id_id']: r for r in G('kyc_details')}
bank = {r['user_id_id']: r for r in G('bank_details')}
inf_name = {r['id']: ' '.join(filter(None, [cap(r['first_name']), cap(r['last_name'])])) for r in G('influencer_details')}
brand_name = {r['id']: r['organization_name'] or ' '.join(filter(None, [r['first_name'], r['last_name']])) for r in G('brand_details')}
camp = {r['id']: r for r in G('campaign_details')}
camp_title = lambda cid: (camp[cid]['title'] + ' · ' + brand_name.get(camp[cid]['brand_id'], '?')) if cid in camp else None

C = {}   # collections
# ---------- 4. people ----------
def costs(v):
    l = js(v, [])
    d = l if isinstance(l, dict) else (l[0] if l and isinstance(l[0], dict) else {})
    return {k: num(x) for k, x in d.items() if num(x)}
soc = []
for r in G('influencer_social_networks'):
    c = costs(r['cost'])
    soc.append(dict(id=int(r['id']), influencer_id=int(r['influencer_id_id']), influencer=inf_name.get(r['influencer_id_id']),
        platform=plat(r['social_network_name']), followers=num(r['follower']), link=txt_(r['link']),
        cost_post=c.get('post'), cost_reel=c.get('reel'), cost_story=c.get('story'), other_costs={k: v for k, v in c.items() if k not in ('post', 'reel', 'story')} or None,
        created_at=dt(r['created_at'])))
C['social_accounts'] = soc
inf = []
for r in G('influencer_details'):
    a = addr.get(r['id'], {}); pc = txt_(a.get('pincode')); dist, st = pin.get(pc, (None, None))
    st = st or cap(txt_(a.get('state'))); sn = socials.get(r['id'], [])
    k = kyc.get(r['id'], {}); b = bank.get(r['id'], {})
    dob = r['dob'] if r['dob'] and r['dob'] >= '1900' else None
    inf.append(dict(id=int(r['id']), name=inf_name[r['id']], username=txt_(r['user_name']), gender={'F': 'Female', 'M': 'Male', 'C': 'Other'}.get(r['gender']),
        birth_year=int(dob[:4]) if dob else None, dob=None if MASK else dob,
        address=None if MASK else (', '.join(filter(None, [txt_(a.get('line_1')), txt_(a.get('line_2'))])) or None), email=mk_email(txt_(r['email'])), phone=mk_phone(txt_(r['contact_number'])), whatsapp=mk_phone(txt_(r['whatsapp_number'])),
        city=cap(txt_(a.get('city'))) if txt_(a.get('city')) and txt_(a.get('city')).lower() != (txt_(a.get('state')) or '').lower() else dist,
        district=dist, state=st, pincode=pc, categories=[x.lower() for x in js(r['category'], [])] if r['category'] else [],
        profile_title=txt_(r['profile_title']), avg_engagement=num(r['avg_user_engagement']), base_charge=num(r['basic_charges_per_cost_int']),
        experience=txt_(r['experience_in_years']), platforms=sorted({plat(s['social_network_name']) for s in sn if s['social_network_name']}),
        total_followers=sum(num(s['follower']) or 0 for s in sn), accounts=len(sn),
        kyc_pan=bool(txt_(k.get('pan_card_number'))), kyc_aadhaar=bool(txt_(k.get('aadhar_card_number'))), bank_added=bool(txt_(b.get('account_number'))),
        about=txt_(r['about_yourself']), status=active(r['status']), created_at=dt(r['created_at'])))
C['influencers'] = inf
C['brands'] = [dict(id=int(r['id']), name=txt_(r['organization_name']), contact=' '.join(filter(None, [txt_(r['first_name']), txt_(r['last_name'])])) or None,
    org_type=txt_(r['organization_type']), email=mk_email(txt_(r['email'])), phone=mk_phone(txt_(r['contact_number'])), website=txt_(r['site_url']),
    address=None if MASK else txt_(r['address']), zipcode=txt_(r['zipcode']), state=state.get(r['state_id']), about=txt_(r['about_organization']),
    campaigns=sum(1 for c in camp.values() if c['brand_id'] == r['id']), status=active(r['status']), created_at=dt(r['created_at'])) for r in G('brand_details')]
team = []
for r in G('admin_details'): team.append(dict(name=f"{r['first_name']} {r['last_name']}", role=r['admin_type'], email=mk_email(r['email']), phone=mk_phone(r['phone']), permissions=None, created_at=dt(r['created_at'])))
for r in G('roles_createnewrole'):
    p = js(r['assignroles'], {})
    team.append(dict(name=f"{cap(r['fname'])} {cap(r['lname'])}", role=dsg.get(r['designation_id']), email=mk_email(r['email']), phone=mk_phone(r['phone']),
        permissions=sorted({perm.get(str(i), str(i)) for l in p.values() for i in l}) or None, created_at=dt(r['created_at'])))
for i, r in enumerate(team, 1): r['id'] = i
C['team'] = team
C['kyc_and_banks'] = [dict(id=int(k['id']), influencer_id=int(k['user_id_id']), influencer=inf_name.get(k['user_id_id']), pan_provided=bool(txt_(k['pan_card_number'])),
    aadhaar_provided=bool(txt_(k['aadhar_card_number'])), bank_name=txt_(bank.get(k['user_id_id'], {}).get('bank_name')), ifsc=txt_(bank.get(k['user_id_id'], {}).get('ifsc_code')),
    account_last4=(txt_(bank.get(k['user_id_id'], {}).get('account_number')) or '')[-4:] or None, created_at=dt(k['created_at'])) for k in G('kyc_details')]

# ---------- 5. campaigns & money ----------
dlv = {r['id']: r for r in G('campaign_social_media_deliverables')}
m2m = collections.defaultdict(list)
for r in G('campaign_details_social_media_deliverables'): m2m[r['campaigndetails_id']].append(int(r['campaignsocialmediadeliverable_id']))
C['campaigns'] = [dict(id=int(r['id']), title=r['title'], brand=brand_name.get(r['brand_id']), brand_id=int(r['brand_id']), status=r['status_camp'], category=txt_(r['category']),
    strategy=txt_(r['campain_strategy']), goal=txt_(r['campain_goal']), start=r['from_date'], end=r['to_date'], duration_days=num(r['project_duration_in_days']),
    influencers_needed=num(r['number_of_influencer']), follower_tier=txt_(r['number_of_followers']), budget=num(r['amount']), admin_amount=num(r['admin_amount']),
    per_influencer=num(r['budget_per_influencer']), payout_type=txt_(r['payout_type']), budget_type=txt_(r['budget_type']), gender={'B': 'Both', 'M': 'Male', 'F': 'Female'}.get(r['gender'], r['gender']),
    age_group=(r['age_group'] or '').strip('{}') or None, audience_interest=txt_(r['audience_interest']), industries=pg_arr(r['industry']), deliverable_ids=m2m.get(r['id'], []),
    state=state.get(r['state_id']), about=txt_(r['about_campaign']), brand_note=txt_(r['note_from_brand']), admin_note=txt_(r['note_from_admin']), terms=txt_(r['terms_and_condition']),
    created_at=dt(r['created_at'])) for r in G('campaign_details')]
C['deliverables'] = [dict(id=int(r['id']), platform=plat(r['platform']), deliverables=js(r['deliverables'], []), min_reach=num(r['minimum_reach']), min_engagement=num(r['minimum_engagement']),
    duration_days=num(r['duration_in_day']), influencers=num(r['number_of_influencer']), amount=num(r['amount']), created_at=dt(r['created_at'])) for r in G('campaign_social_media_deliverables')]
pays = collections.defaultdict(list); P = []
bank_all = {b['id']: b['bank_name'] for b in G('bank_details')}
for tbl in ('transition_details', 'bid_transition_details'):
    for r in G(tbl): P.append(dict(ledger=tbl, bid_id=int(r['bid_id_id']), credited=num(r['credit']) or 0, pending=num(r['amount_pending']) or 0, date=dt(r['date']), method=txt_(r['source']),
        utr=txt_(r['utr_number']), bank=txt_(bank_all.get(r['bank_id_id']))))
bidmap = {r['id']: r for r in G('influencer_bid_details')}
for i, p in enumerate(sorted(P, key=lambda x: x['date'] or ''), 1):
    b = bidmap.get(str(p['bid_id']), {}); p['id'] = i; p['influencer'] = inf_name.get(b.get('influencer_id')); p['campaign'] = camp_title(b.get('campaign_details_id')); pays[p['bid_id']].append(p)
C['payments'] = P
sel = {r['bid_id_id']: r for r in G('admins_admin_selected_bid')}
C['bids'] = [dict(id=int(r['id']), campaign=camp_title(r['campaign_details_id']), campaign_id=int(r['campaign_details_id']), influencer=inf_name.get(r['influencer_id']), influencer_id=int(r['influencer_id']),
    amount=num(r['influencer_bid_amount']), status=r['status'], platforms=[plat(x.get('platform')) for x in js(r['extra'], {}).get('social', [])],
    selected_by_admin=(sel[r['id']]['is_selected'] == 't') if r['id'] in sel else None, paid=sum(p['credited'] for p in pays.get(int(r['id']), [])), description=txt_(r['description']), created_at=dt(r['created_at'])) for r in G('influencer_bid_details')]
subs = []
for tbl, stage in (('campaign_document_phase', 'influencer submission'), ('campaign_document_phase_for_approve', 'sent for approval'), ('campaign_document_phase_brand', 'brand review'), ('campaign_document_phase_approval_brand', 'brand approval')):
    for r in G(tbl): subs.append(dict(stage=stage, campaign=camp_title(r['campaign_id_id']), influencer=inf_name.get(r.get('influencer_id_id')), status=r['docs_status'], link=txt_(r['link']), description=txt_(r['description']), created_at=dt(r['created_at'])))
for i, s in enumerate(sorted(subs, key=lambda x: x['created_at'] or ''), 1): s['id'] = i
C['content_submissions'] = subs
C['assignments'] = [dict(id=i, type='admin → brand', campaign=camp_title(r['campaign_id_id']), influencer=None, amount=num(r['bid_amount']), margin=num(r['margin_amount']), status=r['status'], description=txt_(r['description'])) for i, r in enumerate(G('admin_assign_campaign_to_brand'), 1)]
C['assignments'] += [dict(id=100 + i, type='campaign → influencer', campaign=camp_title(r['campaign_id']), influencer=inf_name.get(r['influencers_id']), amount=None, margin=None, status=txt_(r['status']), description=txt_(r['description'])) for i, r in enumerate(G('AssignCampaignsDetails'), 1)]

# ---------- 6. reference, CMS, system ----------
C['categories'] = [dict(id=int(r['id']), name=r['name'], influencers=sum(1 for i in inf if r['name'].lower() in i['categories'])) for r in G('categories')]
cities = collections.Counter(r['state_id'] for r in G('city_details'))
C['locations'] = [dict(id=int(r['id']), type='state', name=cap(r['name']), parent='India', cities=cities.get(r['id'], 0)) for r in G('state_details')]
C['locations'] += [dict(id=1000 + int(r['id']), type='city', name=cap(r['name']), parent=state.get(r['state_id']), cities=None) for r in G('city_details')]
C['pincodes'] = [dict(id=int(r['id']), pincode=r['pincode'], office=cap(r['officeName']), taluk=cap(txt_(r['taluk'])), district=cap(r['districtName']), state=cap(r['stateName'])) for r in G('PinCodeDetails')]
LK = [('AudienceInterest', 'Audience interest'), ('AvgUserEngagement', 'Average engagement'), ('CampaingGoal', 'Campaign goal'), ('CampaingStrategy', 'Campaign strategy'), ('BudgetType', 'Budget type'),
      ('PayoutType', 'Payout type'), ('NumberOfFollowers', 'Follower tier'), ('InfluencerExperience', 'Experience level'), ('SocialMediaNetworkCrud', 'Social network'), ('RolesPermission', 'Permission'), ('RolesDesignation', 'Designation')]
C['lookups'] = [dict(id=0, list=l, value=r['name']) for t, l in LK for r in G(t)]
for i, r in enumerate(C['lookups'], 1): r['id'] = i
AUD = {'id', 'created_by', 'created_at', 'updated_by', 'updated_at', 'status', 'extra'}
cms_tabs = [t for t in T if t.startswith('cms_') or re.match(r'^(About|Hero|Service|Categories|Faq|FAQ|Our|Testimonial|Statistics|SingleStat|SocialMedia(?!Network)|CallToAction|ListService|PartnerAnd)', t)]
cms = []
for t in cms_tabs:
    for r in G(t):
        f = {k: v for k, v in r.items() if k not in AUD and txt_(v) and not k.endswith('_id') and k != 'id'}
        pg = next((p for p in ('Brand', 'Influencer', 'About', 'Services', 'Main') if t.endswith(p) or p in t), 'Site')
        title = next((v for k, v in f.items() if 'title' in k.lower() or 'heading' in k.lower()), None) or next(iter(f.values()), '')
        cms.append(dict(page=('Home' if pg == 'Main' else pg), section=re.sub(r'(?<=[a-z])(?=[A-Z])|_', ' ', t.replace('cms_', 'Site ')).strip().title(), headline=title[:120], fields=f, updated_at=dt(r.get('updated_at'))))
for i, r in enumerate(cms, 1): r['id'] = i
C['website_content'] = cms
ctype = {r['id']: r['model'] for r in G('django_content_type')}
adm = {r['id']: f"{r['first_name']} {r['last_name']}" for r in G('admin_details')}
def msg(m):
    l = js(m, None)
    if not isinstance(l, list): return m or None
    out = []
    for x in l:
        for k, v in (x.items() if isinstance(x, dict) else []): out.append(k + (': ' + ', '.join(v.get('fields', [])) if isinstance(v, dict) and v.get('fields') else ''))
    return '; '.join(out) or None
C['activity_log'] = [dict(id=int(r['id']), time=dt(r['action_time']), user=adm.get(r['user_id'], 'Admin #' + r['user_id']), action={'1': 'Added', '2': 'Changed', '3': 'Deleted'}.get(r['action_flag']),
    model=ctype.get(r['content_type_id']), object=r['object_repr'], change=msg(r['change_message'])) for r in G('django_admin_log')]
C['contact_messages'] = [dict(id=int(r['id']), name=r['name'], email=mk_email(r['email']), subject=r['subject'], message=r['tellus'], created_at=dt(r['created_at'])) for r in G('admins_contactsus')]
C['signup_log'] = [dict(id=int(r['id']), type=r['type'], phone=mk_phone(r['phone']), created_at=dt(r['created_at'])) for r in G('home_user_register')]

# ---------- 7. metadata (columns, labels, groups) ----------
M = {  # name: (label, group, description, primary column, [(key, label, type)])
 'influencers': ('Influencers', 'People', 'Creators registered on the platform, with location, categories and reach.', 'name',
   [('id','ID','num'),('name','Name','text'),('phone','Phone','text'),('email','Email','text'),('city','City','text'),('state','State','text'),('categories','Categories','list'),('platforms','Platforms','list'),('total_followers','Followers','num'),('gender','Gender','badge'),('accounts','Accounts','num'),('base_charge','Base charge (₹)','money'),('status','Status','badge'),('created_at','Joined','date')]),
 'social_accounts': ('Social accounts', 'People', 'Every social profile linked to an influencer, with followers and price per post/reel/story.', 'influencer',
   [('id','ID','num'),('influencer','Influencer','text'),('platform','Platform','badge'),('followers','Followers','num'),('cost_post','Post (₹)','money'),('cost_reel','Reel (₹)','money'),('cost_story','Story (₹)','money'),('link','Profile','url'),('created_at','Added','date')]),
 'brands': ('Brands', 'People', 'Companies that create campaigns.', 'name',
   [('id','ID','num'),('name','Brand','text'),('contact','Contact person','text'),('org_type','Type','text'),('state','State','text'),('campaigns','Campaigns','num'),('website','Website','url'),('email','Email','text'),('phone','Phone','text'),('status','Status','badge'),('created_at','Joined','date')]),
 'team': ('Admin team', 'People', 'Admin and staff accounts with their roles (passwords removed).', 'name',
   [('id','ID','num'),('name','Name','text'),('role','Role','badge'),('permissions','Permissions','list'),('email','Email','text'),('phone','Phone','text'),('created_at','Created','date')]),
 'kyc_and_banks': ('KYC & banks', 'People', 'Which influencers provided PAN / Aadhaar / bank details. Numbers are never exported.', 'influencer',
   [('id','ID','num'),('influencer','Influencer','text'),('pan_provided','PAN','bool'),('aadhaar_provided','Aadhaar','bool'),('bank_name','Bank','text'),('ifsc','IFSC','text'),('account_last4','Acct ending','text'),('created_at','Created','date')]),
 'campaigns': ('Campaigns', 'Campaigns & money', 'Brand campaigns with budget, goal, audience and status.', 'title',
   [('id','ID','num'),('title','Title','text'),('brand','Brand','text'),('status','Status','badge'),('category','Category','text'),('goal','Goal','text'),('start','Start','date'),('end','End','date'),('influencers_needed','Influencers','num'),('budget','Budget (₹)','money'),('per_influencer','Per influencer (₹)','money'),('payout_type','Payout','badge')]),
 'deliverables': ('Deliverables', 'Campaigns & money', 'Platform deliverable packages used by campaigns.', 'platform',
   [('id','ID','num'),('platform','Platform','badge'),('deliverables','Deliverables','list'),('influencers','Influencers','num'),('duration_days','Days','num'),('min_reach','Min reach','num'),('amount','Amount (₹)','money')]),
 'bids': ('Bids', 'Campaigns & money', 'Influencer bids on campaigns and how much has been paid.', 'influencer',
   [('id','ID','num'),('influencer','Influencer','text'),('campaign','Campaign','text'),('amount','Bid (₹)','money'),('paid','Paid (₹)','money'),('status','Status','badge'),('platforms','Platforms','list'),('selected_by_admin','Selected','bool'),('created_at','Created','date')]),
 'payments': ('Payments', 'Campaigns & money', 'Payment ledger entries (both ledger tables merged).', 'influencer',
   [('id','ID','num'),('influencer','Influencer','text'),('campaign','Campaign','text'),('credited','Paid (₹)','money'),('pending','Pending (₹)','money'),('method','Method','badge'),('utr','UTR','text'),('bank','Bank','text'),('date','Date','date')]),
 'content_submissions': ('Content submissions', 'Campaigns & money', 'Content/document phases: submission, approval and brand review.', 'campaign',
   [('id','ID','num'),('stage','Stage','badge'),('campaign','Campaign','text'),('influencer','Influencer','text'),('status','Status','badge'),('link','Link','url'),('created_at','Created','date')]),
 'assignments': ('Assignments', 'Campaigns & money', 'Campaign assignments to brands and influencers.', 'campaign',
   [('id','ID','num'),('type','Type','badge'),('campaign','Campaign','text'),('influencer','Influencer','text'),('amount','Amount (₹)','money'),('margin','Margin (₹)','money'),('status','Status','badge')]),
 'categories': ('Categories', 'Reference', 'Influencer/campaign categories and how many influencers use each.', 'name', [('id','ID','num'),('name','Category','text'),('influencers','Influencers','num')]),
 'locations': ('States & cities', 'Reference', 'Indian states and cities.', 'name', [('id','ID','num'),('type','Type','badge'),('name','Name','text'),('parent','State','text'),('cities','Cities','num')]),
 'pincodes': ('Pincodes', 'Reference', 'Post-office pincode directory.', 'pincode', [('pincode','Pincode','text'),('office','Post office','text'),('taluk','Taluk','text'),('district','District','text'),('state','State','text')]),
 'lookups': ('Dropdown options', 'Reference', 'All option lists used in forms (goals, strategies, tiers, roles …).', 'value', [('list','List','badge'),('value','Value','text')]),
 'website_content': ('Website content', 'Website & system', 'CMS blocks for every public page (hero, services, FAQ, footer …). Click a row to see all text.', 'headline',
   [('page','Page','badge'),('section','Section','text'),('headline','Headline','text'),('updated_at','Updated','date')]),
 'activity_log': ('Admin activity', 'Website & system', 'Audit trail of everything admins added, changed or deleted.', 'object',
   [('time','Time','date'),('user','User','text'),('action','Action','badge'),('model','Record type','text'),('object','Record','text'),('change','Change','text')]),
 'contact_messages': ('Contact messages', 'Website & system', 'Messages sent through the website contact form.', 'subject', [('id','ID','num'),('name','Name','text'),('email','Email','text'),('subject','Subject','text'),('message','Message','text'),('created_at','Received','date')]),
 'signup_log': ('Signup log', 'Website & system', 'Phone registrations (OTP codes removed).', 'type', [('id','ID','num'),('type','Type','badge'),('phone','Phone','text'),('created_at','Date','date')]),
}
CORE = {'influencers': ['name','phone','email','city','state','categories','total_followers'], 'social_accounts': ['influencer','platform','followers','link'],
        'brands': ['name','contact','phone','email','campaigns'], 'campaigns': ['title','brand','status','budget','start','end'], 'bids': ['influencer','campaign','amount','paid','status'],
        'activity_log': ['time','user','action','model','object']}
FILTERS = {'influencers': ['state','gender','platforms'], 'social_accounts': ['platform'], 'brands': ['state','status'], 'campaigns': ['status','category'], 'bids': ['status'],
           'content_submissions': ['stage','status'], 'activity_log': ['action','model'], 'lookups': ['list'], 'locations': ['type'], 'website_content': ['page'], 'signup_log': ['type'], 'assignments': ['type']}
# ---------- 8. overview stats ----------
cnt = lambda it: [{'label': k, 'value': v} for k, v in collections.Counter(x for x in it if x).most_common()]
plat_f = collections.Counter(); plat_n = collections.Counter()
for s in soc:
    if s['platform']: plat_n[s['platform']] += 1; plat_f[s['platform']] += s['followers'] or 0
months = collections.Counter(i['created_at'][:7] for i in inf if i['created_at'])
tier = lambda n: 'Nano (<10k)' if n < 1e4 else 'Micro (10k–100k)' if n < 1e5 else 'Macro (100k–1M)' if n < 1e6 else 'Mega (1M+)'
cats = collections.Counter(c for i in inf for c in i['categories'])
stats = dict(
 kpis=[('Influencers', len(inf)), ('Social accounts', len(soc)), ('Total reach', sum(i['total_followers'] for i in inf)), ('Brands', len(C['brands'])), ('Campaigns', len(C['campaigns'])),
       ('Campaign budget ₹', sum(c['budget'] or 0 for c in C['campaigns'])), ('Bids', len(C['bids'])), ('Paid out ₹', sum(p['credited'] for p in P))],
 signups=[{'label': k, 'value': v} for k, v in sorted(months.items())], gender=cnt(i['gender'] for i in inf),
 platforms=[{'label': k, 'value': v, 'extra': plat_f[k]} for k, v in plat_n.most_common(10)], categories=[{'label': k, 'value': v} for k, v in cats.most_common(10)],
 states=cnt(i['state'] for i in inf)[:10], tiers=cnt(tier(i['total_followers']) for i in inf), campaign_status=cnt(c['status'] for c in C['campaigns']), bid_status=cnt(b['status'] for b in C['bids']))
# ---------- 9. write ----------
os.makedirs(OUT + '/collections', exist_ok=True)
man = dict(generated=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), source=os.path.basename(SRC), masked=MASK, stats=stats, groups=[], collections={})
for name in M:
    rows = C[name]
    label, grp, desc, prim, cols = M[name]
    rows = [{k: v for k, v in r.items() if v not in (None, [], {})} for r in rows]
    json.dump(rows, open(f'{OUT}/collections/{name}.json', 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    man['collections'][name] = dict(label=label, group=grp, description=desc, primary=prim, count=len(rows), file=f'data/collections/{name}.json', filters=FILTERS.get(name, []), columns=[dict(key=k, label=l, type=t, core=k in CORE.get(name, [c[0] for c in cols])) for k, l, t in cols])
    g = next((x for x in man['groups'] if x['label'] == grp), None) or man['groups'].append(dict(label=grp, collections=[])) or man['groups'][-1]
    g['collections'].append(name)
man['excluded'] = {'django_session / user_auths password / OTP columns / request_payload': 'secrets – removed for safety', 'django_migrations, auth_permission, django_content_type, auth_group*': 'framework internals, no business data', 'KYC/bank number columns': 'only "provided yes/no" and last 4 digits kept'}
json.dump(man, open(OUT + '/manifest.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print(f"{'MASKED' if MASK else 'UNMASKED'} build: {sum(len(v) for v in C.values())} rows in {len(C)} collections")
for n, r in C.items(): print(f'  {n:22s}{len(r):7d}  {os.path.getsize(f"{OUT}/collections/{n}.json")/1024:8.0f} KB')
