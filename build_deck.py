# -*- coding: utf-8 -*-
"""產生 deck.json：球員卡牌遊戲的資料。
- 每位球員的基本能力（打者 8 項／投手 8 項），用整季數據＋全國賽逐球紀錄算
- 每一場、每位球員一張「場次卡」，依那場表現分 藍／黃／紅／紫
- 特殊卡：全壘打、逆轉、關鍵三振這類「某一個瞬間」
全部只用比賽結果（安打、長打、保送、三振、失分、局數、盜壘），不用球種、落點。
用法：python build_deck.py   （需要網路，會讀雲端比賽紀錄）"""
import json, re, sys, os, collections, datetime, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('bc', os.path.join(HERE, 'build_cards.py'))
bc = importlib.util.module_from_spec(spec); spec.loader.exec_module(bc)

SINCE = bc.SINCE
HIT = {'1B', '2B', '3B', 'HR'}
K_OUT = ('三振看', '三振揮')
AB_BAT = ['打擊', '力量', '選球', '上壘', '關鍵', '抗三振', '跑壘', '穩定']
AB_PIT = ['控球', '三振', '壓制', '防禦', '耐力', '好球', '關鍵', '穩定']

def clamp(v, lo=40, hi=95): return max(lo, min(hi, v))
def floor60(v): return 60 + (max(40, v) - 40) * 35.0 / 55   # 能力值最差 60，上不封頂：40 以上等比例往上換，高低順序不變
def shrink(v, n, full):   # 樣本少的往 62 靠，避免 1 打數 1 安就變神
    w = min(1.0, n / float(full)); return 62 + (v - 62) * w
def f3(x):
    try: return float(str(x).replace('%', ''))
    except Exception: return None
def ip_outs(s):
    m = re.match(r'^(\d+)(?:\.(\d))?$', str(s or '').strip())
    return int(m.group(1)) * 3 + int(m.group(2) or 0) if m else 0

def game_lines(g):
    """一場比賽裡，成大每位球員的打擊／投球紀錄＋特殊瞬間"""
    us = bc.our_side(g); them = 'home' if us == 'away' else 'away'
    ev = g.get('events') or []
    ids = {}
    for sd in ('home', 'away'):
        t = (g.get('teams') or {}).get(sd) or {}
        for p in (t.get('lineup') or []) + (t.get('bench') or []):
            if p and p.get('id'): ids[p['id']] = bc.pk(p.get('name'))
    pos = {}
    for p in ((g.get('teams') or {}).get(us) or {}).get('lineup') or []:
        if p and p.get('pos'): pos[bc.pk(p.get('name'))] = p['pos']
    bat = collections.defaultdict(collections.Counter); pit = collections.defaultdict(collections.Counter)
    cur = {}
    for sd in ('home', 'away'):
        lu = ((g.get('teams') or {}).get(sd) or {}).get('lineup') or []
        tp = next((p for p in lu if p and p.get('pos') == 'P'), None)
        f = next((e for e in ev if e.get('type') == 'sub' and e.get('kind') == '投手更換' and bc.side_of_sub(e) == sd and e.get('outPlayerName')), None)
        cur[sd] = f['outPlayerName'] if f else (tp['name'] if tp else '')
    nx = [j for j, x in enumerate(ev) if x.get('type') != 'sub']
    for i, e in enumerate(ev):
        tp = e.get('type')
        if tp == 'sub':
            if e.get('kind') == '投手更換': cur[bc.side_of_sub(e)] = e.get('inPlayerName')
            continue
        if e.get('fieldingTeam') and e.get('pitcherName'): cur[e['fieldingTeam']] = e['pitcherName']
        if tp == 'steal' and e.get('battingTeam') == us:
            who = ids.get(((e.get('basesBefore') or {}).get(str(e.get('from'))) or ''), '')
            if who:
                ok = str(e.get('result') or '') in ('成功', '安全')
                bat[who]['SB' if ok else 'CS'] += 1
            continue
        o = e.get('outcome') if tp == 'battedball' else (e.get('finalOutcome') if tp == 'pitch' else None)
        b = e.get('basesBefore') or {}; risp = bc.on(b, 2) or bc.on(b, 3)
        if e.get('battingTeam') == us and o:
            x = bat[bc.pk(e.get('batterName'))]; x['PA'] += 1
            if o in HIT: x['H'] += 1; x[o] += 1
            if o in ('BB', 'HBP'): x['BB'] += 1
            if o in K_OUT: x['K'] += 1
            if o not in ('BB', 'HBP', 'SH', 'SF'): x['AB'] += 1
            x['RBI'] += int(e.get('rbi') or 0)
            if risp: x['RISP'] += 1; x['RISP_H'] += 1 if o in HIT else 0
        if e.get('fieldingTeam') == us and tp in ('pitch', 'battedball', 'steal', 'pickoff', 'wp'):
            p = pit[bc.pk(cur.get(us))]
            k = nx.index(i); ob = int(e.get('outsBefore') or 0); outs = max(0, 3 - ob)
            if k + 1 < len(nx):
                e1 = ev[nx[k + 1]]
                if e1.get('inningBefore') == e.get('inningBefore') and e1.get('halfBefore') == e.get('halfBefore'): outs = max(0, int(e1.get('outsBefore') or 0) - ob)
            p['outs'] += outs; p['R'] += bc.runs_of(e)
            if tp == 'pitch':
                p['NP'] += 1
                if str(e.get('pitchResult') or '') not in ('ball', 'hbp'): p['STR'] += 1
            if o:
                p['BF'] += 1
                if o in K_OUT: p['K'] += 1
                if o in ('BB', 'HBP'): p['BB'] += 1
                if o in HIT: p['H'] += 1
                if risp: p['RISP'] += 1; p['RISP_OK'] += 0 if (o in HIT or o in ('BB', 'HBP')) else 1
    return us, them, bat, pit, pos

def bat_line(x):
    s = '%d 打數 %d 安' % (x['AB'], x['H'])
    extra = []
    if x['HR']: extra.append('%d 轟' % x['HR'])
    if x['RBI']: extra.append('%d 打點' % x['RBI'])
    if x['3B']: extra.append('%d 三安' % x['3B'])
    if x['2B']: extra.append('%d 二安' % x['2B'])
    if x['BB']: extra.append('%d 保送' % x['BB'])
    if x['K']: extra.append('%d 三振' % x['K'])
    if x['SB']: extra.append('%d 盜壘' % x['SB'])
    return s + ('・' + '・'.join(extra[:3]) if extra else '')
def pit_line(x):
    ip = '%d.%d' % (x['outs'] // 3, x['outs'] % 3) if x['outs'] % 3 else str(x['outs'] // 3)
    s = '%s 局 %s' % (ip, '無失分' if x['R'] == 0 else '失 %d 分' % x['R'])
    return s + ('・%d 三振' % x['K'] if x['K'] else '') + ('・%d 保送' % x['BB'] if x['BB'] and len(s) < 12 else '')
def bat_tier(x):
    sc = x['H'] * 2 + x['2B'] + x['3B'] * 2 + x['HR'] * 4 + x['BB'] + x['RBI'] + x['SB'] * 0.5 - x['K'] - (x['AB'] - x['H']) * 0.5
    if x['PA'] >= 3 and x['H'] == 0 and (x['K'] >= 2 or sc <= -2): return 'b'
    if sc >= 9: return 'p'
    if sc >= 4.5: return 'r'
    return 'y'
def pit_tier(x):
    sc = x['outs'] / 3.0 * 2 + x['K'] - x['R'] * 2 - x['BB'] * 0.5
    if (x['R'] >= 3 and x['outs'] < 6) or sc <= -3: return 'b'
    if (x['outs'] >= 12 and x['R'] <= 1) or sc >= 10: return 'p'
    if sc >= 4: return 'r'
    return 'y'

SKILL = {'hr': ['一棒定江山', '一場一次：這個打席必定是長打以上'],
         'clutch': ['逆轉之心', '一場一次：落後或平手時，這個打席安打機率大增'],
         'k': ['火消', '一場一次：這個打者必定三振'],
         'save': ['關門', '一場一次：這半局對手打擊大幅下降'],
         'streak': ['手感發燙', '一場一次：這個打席必定安打']}

# 整季數據：從球隊數據網站（player hub）匯出的每場個人成績 hub_season.json。
# 只算正式比賽：排除隊內賽 9/19（白隊 vs 我方）、10/03（成大藍 vs 成大白）。大專盃那幾場另外加總，拿來算近況 ▲▼。
EXCLUDE_DATES = {'2026-10-03', '2026-09-19'}
ALIAS = {'謝安倫': '謝安綸'}   # 網站上同一人的不同寫法
def hub_season():
    d = json.load(open(os.path.join(HERE, 'hub_season.json'), encoding='utf-8'))
    ok = {g['id'] for g in d['games'] if g['date'] not in EXCLUDE_DATES}
    uc = {g['id'] for g in d['games'] if g.get('u') and g['id'] in ok}
    out = {'bat': {}, 'pit': {}, 'ubat': {}, 'upit': {}, 'n_games': len(ok)}
    for kind in ('bat', 'pit'):
        for n0, per in d[kind].items():
            n = ALIAS.get(n0, n0)
            for gid, x in per.items():
                if gid not in ok: continue
                for key, ids in ((kind, ok), ('u' + kind, uc)):
                    if gid not in ids: continue
                    c = out[key].setdefault(n, collections.Counter())
                    c.update({k: v for k, v in x.items()}); c['G'] += 1
                    if kind == 'bat' and x.get('H'): c['GH'] += 1
    return out
def ops_of(c):
    ab = c['AB']; den = ab + c['BB'] + c['HBP'] + c['SF']
    avg = c['H'] / float(ab) if ab else 0.0; obp = (c['H'] + c['BB'] + c['HBP']) / float(den) if den else 0.0; slg = c['TB'] / float(ab) if ab else 0.0
    return avg, obp, slg
def f3s(x): return ('%.3f' % x)[1:] if x < 1 else '%.3f' % x
def sb_of(c):
    if not c or not c['PA']: return {}
    avg, obp, slg = ops_of(c)
    return {'出賽': c['G'], '打擊率': f3s(avg), '上壘率': f3s(obp), '長打率': f3s(slg), 'OPS': f3s(obp + slg), '安打': c['H'], '打點': c['RBI'], '保送': c['BB'], '全壘打': c['HR']}
def spt_of(c):
    if not c or not (c['outs'] or c['BF']): return {}
    ip = c['outs'] / 3.0
    return {'出賽': c['G'], '局數': '%d.%d' % (c['outs'] // 3, c['outs'] % 3), '每九局失分': '%.2f' % (c['R'] * 9 / ip) if ip else '99.00',
            '三振': c['K'], '保送': c['BB'], '好球率': '%.1f%%' % (c['strikes'] * 100.0 / c['pitches']) if c['pitches'] else '—'}

def main():
    players = json.load(open(os.path.join(HERE, 'players.json'), encoding='utf-8'))
    regions = {}
    rp = os.path.join(HERE, 'crop_regions.json')
    if os.path.exists(rp): regions = json.load(open(rp, encoding='utf-8'))
    HS = hub_season()
    lst = bc.get({'action': 'list'}).get('games') or []
    games = [g for g in lst if str(g.get('date') or '') >= SINCE]
    tot_bat = collections.defaultdict(collections.Counter); tot_pit = collections.defaultdict(collections.Counter)
    games_hit = collections.Counter(); games_played = collections.Counter(); posc = collections.defaultdict(collections.Counter)
    cards = []; gl = []
    rec_bat = collections.defaultdict(collections.Counter); rec_pit = collections.defaultdict(collections.Counter)
    last = max([str(g.get('date') or '') for g in games] or [''])
    try: cutoff = (datetime.date.fromisoformat(last) - datetime.timedelta(days=30)).isoformat()
    except Exception: cutoff = ''
    for g0 in games:
        gid = g0['gameId']; g = bc.get({'action': 'latest', 'gameId': gid}).get('game')
        if not g or len(g.get('events') or []) < 20: continue
        us, them, bat, pit, pos = game_lines(g)
        opp = bc.short(((g.get('teams') or {}).get(them) or {}).get('name') or '')
        date = str(g.get('date') or '')
        gl.append({'gid': gid, 'date': date, 'opp': opp})
        for n, p in pos.items(): posc[n][p] += 1
        for n, x in bat.items():
            if n not in players: continue
            tot_bat[n].update(x); games_played[n] += 1
            if date >= cutoff: rec_bat[n].update(x); games_hit[n] += 1 if x['H'] else 0
            if x['PA']:
                cards.append({'id': 'b_%s_%s' % (gid, n), 'p': n, 'kind': 'bat', 't': bat_tier(x), 'gid': gid, 'date': date, 'opp': opp,
                              'big': '%d/%d' % (x['H'], x['AB']), 'line': bat_line(x)})
        for n, x in pit.items():
            if n not in players or not (x['outs'] or x['BF']): continue
            tot_pit[n].update(x)
            if date >= cutoff: rec_pit[n].update(x)
            ip = '%d.%d' % (x['outs'] // 3, x['outs'] % 3) if x['outs'] % 3 else str(x['outs'] // 3)
            cards.append({'id': 'p_%s_%s' % (gid, n), 'p': n, 'kind': 'pit', 't': pit_tier(x), 'gid': gid, 'date': date, 'opp': opp,
                          'big': ip, 'line': pit_line(x)})
        # 特殊卡：用名場面卡（傳說）的規則挑「瞬間」
        for n, cs in bc.game_cards(g, gid).items():
            if n not in players: continue
            for c in cs:
                if c.get('rar') != 'l' or re.match(r'^(失誤上壘|野手選擇|保送|觸身)', c['lb']): continue
                lb = c['lb']; kind = c.get('kind'); ev0 = (g.get('events') or [])[c['ei']] if c['ei'] < len(g.get('events') or []) else {}
                sk = 'hr' if lb.startswith('全壘打') else ('save' if ('救援' in lb or '關門' in lb) else ('k' if '三振' in lb else 'clutch'))
                main_lb = re.sub(r'（.*?）', '', lb)
                # 傳說卡觸發用：結果、情境、說明文字（只寫結果，不寫落點方向）
                o = ev0.get('outcome') if ev0.get('type') == 'battedball' else ev0.get('finalOutcome')
                res = o if o in HIT else ('K' if sk == 'k' else ('SV' if sk == 'save' else '1B'))
                cond = ('loaded' if '滿壘' in lb else 'risp') if sk == 'k' else ('save' if sk == 'save' else
                       ('behind' if ('追平' in lb or '逆轉' in lb) else ('tied' if '超前' in lb else ('early' if '先馳' in lb else 'late'))))
                HTXT = {'1B': '一壘安打', '2B': '二壘安打', '3B': '三壘安打', 'HR': '全壘打'}
                eff = '一棒追平比分' if '追平' in lb else ('一棒逆轉戰局' if '逆轉' in lb else ('打出超前分' if '超前' in lb else ('先馳得點' if '先馳' in lb else '')))
                inn_t = c['inn'].replace('上', ' 局上').replace('下', ' 局下')
                m = re.match(r'\d{4}-(\d{2})-(\d{2})', date); md = '%d/%d' % (int(m.group(1)), int(m.group(2))) if m else date
                rbi = int(ev0.get('rbi') or 0)
                if kind == 'bat': desc = '%s 對戰%s，%s，%s擊出%s%s' % (md, opp, inn_t, n, HTXT.get(res, '安打'), ('，' + eff) if eff else ('，帶有 %d 分打點' % rbi if rbi else ''))
                elif sk == 'k': desc = '%s 對戰%s，%s，%s在%s投出三振，化解危機' % (md, opp, inn_t, n, '滿壘' if cond == 'loaded' else '得點圈有人')
                else: desc = '%s 對戰%s，%s，%s上場%s，守住勝利' % (md, opp, inn_t, n, '驚險關門' if '驚險' in lb else '救援成功')
                cards.append({'id': 's_%s_%s_%d' % (gid, n, c['ei']), 'p': n, 'kind': kind, 't': 's', 'gid': gid, 'date': date, 'opp': opp,
                              'big': 'HR' if sk == 'hr' else ('K' if sk == 'k' else ('SV' if sk == 'save' else '!')),
                              'line': '%s・%s' % (inn_t, main_lb), 'skill': SKILL[sk], 'sk': sk, 'res': res, 'cond': cond, 'desc': desc, 'inn': c['inn']})
    # ---- 大專盃以外的正式比賽：用數據網站的每場成績做場次卡（大專盃那幾場上面已經用逐球紀錄做過） ----
    hub = json.load(open(os.path.join(HERE, 'hub_season.json'), encoding='utf-8'))
    have = {x['gid'] for x in gl}
    OURS = ('成大', '我方', '成功大學')
    def opp_of(t):
        a = [x for x in str(t).split('@') if x not in OURS]
        o = bc.short(a[0]) if a else ''
        return {'雲林科大': '雲科'}.get(o, o)
    order = [g for g in hub['games'] if g['date'] not in EXCLUDE_DATES]
    def hb_bat(x):
        c = collections.Counter({k: int(v or 0) for k, v in x.items()}); c['BB'] = c['BB'] + c['HBP']; return c
    def hb_pit(x):
        c = collections.Counter({k: int(v or 0) for k, v in x.items()}); c['BB'] = c['BB'] + c['HBP']; return c
    for g in order:
        if g['id'] in have: continue
        opp = opp_of(g['t']); gl.append({'gid': g['id'], 'date': g['date'], 'opp': opp})
        for n0, per in hub['bat'].items():
            n = ALIAS.get(n0, n0); x = per.get(g['id'])
            if n not in players or not x or not x.get('PA'): continue
            x = hb_bat(x)
            cards.append({'id': 'b_%s_%s' % (g['id'], n), 'p': n, 'kind': 'bat', 't': bat_tier(x), 'gid': g['id'], 'date': g['date'], 'opp': opp,
                          'big': '%d/%d' % (x['H'], x['AB']), 'line': bat_line(x)})
        for n0, per in hub['pit'].items():
            n = ALIAS.get(n0, n0); x = per.get(g['id'])
            if n not in players or not x or not (x.get('outs') or x.get('BF')): continue
            x = hb_pit(x); ip = '%d.%d' % (x['outs'] // 3, x['outs'] % 3) if x['outs'] % 3 else str(x['outs'] // 3)
            cards.append({'id': 'p_%s_%s' % (g['id'], n), 'p': n, 'kind': 'pit', 't': pit_tier(x), 'gid': g['id'], 'date': g['date'], 'opp': opp,
                          'big': ip, 'line': pit_line(x)})
    # ---- 跨場特殊卡：連續 N 場的紀錄（只看這位球員有上場的正式比賽，依日期排） ----
    def md(d): return '%d/%02d' % (int(d[5:7]), int(d[8:10]))
    STREAK = [('bat', 'hit', lambda x: x.get('H', 0) >= 1, 5, '連續 %d 場安打', '1B', 'mid', 'streak'),
              ('bat', 'multi', lambda x: x.get('H', 0) >= 2, 3, '連續 %d 場 2 安以上', '1B', 'mid', 'streak'),
              ('bat', 'hr', lambda x: x.get('HR', 0) >= 1, 2, '連續 %d 場開轟', 'HR', 'mid', 'hr'),
              ('bat', 'rbi', lambda x: x.get('RBI', 0) >= 1, 4, '連續 %d 場有打點', '2B', 'risp', 'clutch'),
              ('pit', 'zero', lambda x: x.get('R', 0) == 0 and x.get('outs', 0) >= 3, 3, '連續 %d 場無失分（每場至少 1 局）', 'K', 'risp', 'k')]
    for kind, key, ok, mn, txt, res, cond, sk in STREAK:
        for n0, per in hub[kind].items():
            n = ALIAS.get(n0, n0)
            if n not in players: continue
            seq = [(g, per[g['id']]) for g in order if g['id'] in per and (per[g['id']].get('PA') if kind == 'bat' else (per[g['id']].get('outs') or per[g['id']].get('BF')))]
            run = []
            for g, x in seq + [(None, None)]:
                if g is not None and ok(x): run.append(g); continue
                if len(run) >= mn:
                    a, b = run[0], run[-1]; span = '%s–%s' % (md(a['date']), md(b['date']))
                    who = '%s %s' % (span, txt % len(run))
                    cards.append({'id': 'x_%s_%s_%s' % (key, n, a['id']), 'p': n, 'kind': kind, 't': 's', 'gid': '', 'date': b['date'], 'opp': '', 'span': span,
                                  'big': 'x%d' % len(run), 'line': txt % len(run), 'skill': SKILL[sk], 'sk': sk, 'res': res, 'cond': cond,
                                  'desc': '%s，%s%s。' % (span, n, txt % len(run)), 'inn': ''})
                run = []
    out_players = {}
    for n, v in players.items():
        if n.startswith('_'): continue
        hb = HS['bat'].get(n) or collections.Counter(); hp = HS['pit'].get(n) or collections.Counter()
        sb = sb_of(hb); spt = spt_of(hp)
        tb = tot_bat[n]; tp = tot_pit[n]
        roles = []; base = {}
        if sb or tb['PA']:
            roles.append('bat')
            avg = f3(sb.get('打擊率')) or (tb['H'] / tb['AB'] if tb['AB'] else .25)
            obp = f3(sb.get('上壘率')) or ((tb['H'] + tb['BB']) / tb['PA'] if tb['PA'] else .33)
            slg = f3(sb.get('長打率')) or avg
            g_ = int(sb.get('出賽') or games_played[n] or 1)
            rbi = int(sb.get('打點') or tb['RBI'] or 0); hr = int(sb.get('全壘打') or 0)
            src = hb if hb['PA'] else tb
            pa_est = max(src['PA'], int(round(g_ * 2.6)))
            kp = (src['K'] + 1.6) / (src['PA'] + 8.0)   # 被三振率：整季，樣本少時往 20% 靠
            kp_raw = src['K'] / float(src['PA']) if src['PA'] else None
            risp = (tb['RISP_H'] + 1) / (tb['RISP'] + 4.0)
            raw = [45 + (avg - .2) / .3 * 45,
                   45 + (slg - avg) / .4 * 48 + hr * 3,
                   45 + (obp - avg) / .22 * 48,
                   45 + (obp - .25) / .37 * 50,
                   48 + rbi / float(g_) / 1.4 * 40 + (risp - .25) * 40,
                   92 - kp * 140,
                   60 + tb['SB'] * 6 - tb['CS'] * 5,
                   50 + ((hb['GH'] / float(hb['G'])) if hb['G'] else ((games_hit[n] / float(games_played[n])) if games_played[n] else .5)) * 40]
            base['bat'] = [int(round(floor60(shrink(r, pa_est, 22)))) for r in raw]
            # 打者 OVR：OPS、純長打率、打擊率、被三振率 綜合加權（卡片上只標項目，不寫公式）
            ops = f3(sb.get('OPS')) or (obp + slg); iso = max(0.0, slg - avg)
            s_ops = 40 + (ops - 0.55) / 0.90 * 55; s_iso = 40 + iso / 0.5 * 55; s_avg = 40 + (avg - 0.18) / 0.27 * 55; s_k = 40 + (0.35 - kp) / 0.33 * 55
            bat_ovr = int(round(floor60(shrink(0.45 * s_ops + 0.20 * s_iso + 0.20 * s_avg + 0.15 * s_k, pa_est, 22))))
            bat_meta = {'ops': ops, 'iso': iso, 'avg': avg, 'kp': kp_raw}
        if spt or tp['outs']:
            roles.append('pit')
            outs = hp['outs'] or tp['outs']; ipf = max(outs / 3.0, .34)
            bb = int(spt.get('保送') or tp['BB'] or 0); k = int(spt.get('三振') or tp['K'] or 0)
            ra9 = f3(spt.get('每九局失分')); ra9 = ra9 if ra9 is not None else (tp['R'] * 9 / ipf)
            app = int(spt.get('出賽') or 1); strp = (hp['strikes'] * 100.0 / hp['pitches'] if hp['pitches'] else None) or (tp['STR'] * 100.0 / tp['NP'] if tp['NP'] else 60)
            h9 = (hp['H'] * 9 / (hp['outs'] / 3.0)) if hp['outs'] else (tp['H'] * 9 / (tp['outs'] / 3.0) if tp['outs'] else 9)
            rok = (tp['RISP_OK'] + 1) / (tp['RISP'] + 2.0)
            raw = [95 - bb * 9 / ipf * 4.5,
                   45 + k * 9 / ipf * 4,
                   95 - h9 * 3.5,
                   95 - ra9 * 4,
                   45 + ipf / app * 14,
                   45 + (strp - 48) * 2.2,
                   45 + rok * 45,
                   55 + (1 - min(1, ra9 / 15.0)) * 35]
            base['pit'] = [int(round(floor60(shrink(r, outs, 30)))) for r in raw]
        pos = (posc[n].most_common(1)[0][0] if posc[n] else ('P' if roles == ['pit'] else ''))
        ph = (v.get('photo') or '').replace('img/', '')
        season = {}
        if 'bat' in base:
            m = bat_meta; fx = lambda x: ('%.3f' % x).lstrip('0') if x < 1 else '%.3f' % x
            season['bat'] = {'big': fx(m['ops']), 'txt': 'OPS・打擊率 %s・純長打 %s・被三振 %s' % (fx(m['avg']), fx(m['iso']), ('%d%%' % round(m['kp'] * 100)) if m['kp'] is not None else '—')}
        if 'pit' in base:
            season['pit'] = {'big': str(spt.get('每九局失分') or '—'), 'txt': '每九局失分・%s 局・%d 三振' % (spt.get('局數') or '0', k)}
        # 近況：大專盃的表現 vs 整季（排除 10/03 隊內賽），−4～+4
        trend = {}
        rb = HS['ubat'].get(n) or collections.Counter(); rp = HS['upit'].get(n) or collections.Counter()
        if 'bat' in base and rb['PA']:
            a_, o_, s_ = ops_of(rb); r_ops = o_ + s_
            s_ops = f3(sb.get('OPS')) or r_ops
            trend['bat'] = int(max(-4, min(4, round((r_ops - s_ops) * 6 * min(1.0, rb['PA'] / 12.0)))))
        if 'pit' in base and rp['outs']:
            r_ra9 = rp['R'] * 9 / (rp['outs'] / 3.0); s_ra9 = f3(spt.get('每九局失分')); s_ra9 = r_ra9 if s_ra9 is None else s_ra9
            trend['pit'] = int(max(-4, min(4, round((s_ra9 - r_ra9) / 2.0 * min(1.0, rp['outs'] / 9.0)))))
        out_players[n] = {'school': v.get('school') or '', 'ovr': ({'bat': bat_ovr} if 'bat' in base else {}), 'trend': trend, 'season': season, 'num': str(v.get('num') or ''), 'dept': v.get('dept') or '', 'ph': ph, 'pos': pos, 'roles': roles, 'base': base,
                          'crop': regions.get(ph)}
    # ---- 比賽模擬用的真實比率（只用結果：保送、三振、好球率；不含球種、進壘位置）。樣本少的往全隊平均靠 ----
    for n, v in out_players.items():
        rb = HS['bat'].get(n); rp = HS['pit'].get(n); real = {}
        if rb and rb['PA']:
            pa = float(rb['PA']); w = min(1.0, pa / 40.0)
            real['bb'] = round((rb['BB'] + rb['HBP']) / pa * w + 0.13 * (1 - w), 3)
            real['k'] = round(rb['K'] / pa * w + 0.18 * (1 - w), 3)
        if rp and rp['pitches']:
            np_ = float(rp['pitches']); w = min(1.0, np_ / 250.0)
            real['str'] = round(rp['strikes'] / np_ * w + 0.60 * (1 - w), 3)
        if real: v['real'] = real
    # ---- 學妹（柯宜甄、蘇于倢、王羿萱、陶佑怡、林芝葶）：還沒有正式比賽數據，能力值固定在 50～60（依名字產生、每次一樣），只有基本卡 ----
    import random
    GIRLS = [('柯宜甄', '32', 'p27.jpg', 'bat'), ('蘇于倢', '17', 'p25.jpg', 'bat'), ('王羿萱', '97', 'p26.jpg', 'pit'), ('陶佑怡', '0', 'p28.jpg', 'bat'), ('林芝葶', '', '', 'bat')]
    for n, num, ph, kind in GIRLS:
        rr = random.Random(n); ab = [rr.randint(50, 60) for _ in range(8)]
        out_players[n] = {'school': '', 'ovr': ({'bat': int(round(sum(ab) / 8.0))} if kind == 'bat' else {}), 'trend': {}, 'floor': 45,
                          'season': {kind: {'big': '—', 'txt': '學妹・還沒有正式比賽數據'}}, 'num': num, 'dept': '', 'ph': ph,
                          'pos': 'P' if kind == 'pit' else '', 'roles': [kind], 'base': {kind: ab}, 'crop': regions.get(ph), 'girl': 1}
    # ---- 基本卡：每位球員的整季卡，抽到不加不減 ----
    for n, v in out_players.items():
        for kind in v['roles']:
            sz = v['season'].get(kind) or {}
            cards.append({'id': 'base_%s_%s' % (kind, n), 'p': n, 'kind': kind, 't': 'base', 'gid': '', 'date': '', 'opp': '', 'big': sz.get('big', '—'), 'line': sz.get('txt', '')})
    for c in cards: c['skill'] = c.get('skill')
    data = {'built': datetime.datetime.now().isoformat(timespec='seconds'), 'since': SINCE, 'ab': {'bat': AB_BAT, 'pit': AB_PIT},
            'games': gl, 'players': out_players, 'cards': cards}
    json.dump(data, open(os.path.join(HERE, 'deck.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    cnt = collections.Counter(c['t'] for c in cards)
    print('players', len(out_players), 'cards', len(cards), dict(cnt))

if __name__ == '__main__': main()
