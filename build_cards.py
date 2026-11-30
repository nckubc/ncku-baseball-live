# -*- coding: utf-8 -*-
"""產生 cards.json：11/21 之後每場比賽裡，成大球員的「名場面卡」。
房間頁先讀這個檔（馬上就有），之後有新比賽再從雲端補讀。
用法：python build_cards.py
規則要跟 room.html 的 gameCards() 一樣。"""
import json, re, sys, urllib.request, urllib.parse, datetime

SINCE = '2026-11-21'
API = json.load(open('config.json', encoding='utf-8'))['api']
ALIAS = {'羅博強': '羅博强', '王祥宇': '王祥予', '張晉節': '張晉緁', '謝安倫': '謝安綸', '謝竺亭': '謝竺庭'}
OUT = {'1B': '一安', '2B': '二安', '3B': '三安', 'HR': '全壘打', 'SH': '犧牲觸擊', 'SF': '高飛犧牲打', 'FC': '野手選擇', 'ROE': '失誤上壘'}
def runs_of(e):
    """這一筆事件得了幾分。打擊用紀錄的 runsThisPlay；暴投、捕逸、盜壘、牽制等，用壘上跑者前後的差別來算（少掉的跑者扣掉出局數＝回來得分）"""
    r = int(e.get('runsThisPlay') or 0)
    if r > 0: return r
    adv = e.get('adv'); vals = list(adv.values()) if isinstance(adv, dict) else (adv if isinstance(adv, list) else [])
    c = sum(1 for v in vals if v == 'score')
    t = e.get('type')
    if t in ('pitch', 'battedball'):
        if c: return c
        if e.get('finalOutcome') in ('BB', 'HBP'):
            b = e.get('basesBefore') or {}
            if on(b, 1) and on(b, 2) and on(b, 3): return 1
        return 0
    if t == 'sub': return 0
    bb = e.get('basesBefore') or {}; ba = e.get('basesAfter')
    if ba is None: return c
    before = set(v for v in bb.values() if v); after = set(v for v in (ba or {}).values() if v)
    res = str(e.get('result') or '')
    outs = 1 if any(k in res for k in ('出局', '失敗', '刺殺', '觸殺')) else 0
    return max(c, len(before - after) - outs)

SCHOOL = {'高雄醫學大學': '高醫', '義守大學': '義守', '中正大學': '中正', '崑山科大': '崑科', '崑山科技大學': '崑科', '屏東大學': '屏大', '成功大學': '成大'}
def short(n):
    """學校簡稱：有對照表用對照表；『XX大學』取前兩字（中正、義守）"""
    n = str(n or '').strip()
    if n in SCHOOL: return SCHOOL[n]
    if len(n) == 4 and n.endswith('大學'): return n[:2]
    return n

def pk(n): n = str(n or '').strip(); return ALIAS.get(n, n)
def get(params):
    u = API + '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(u, timeout=90) as r: return json.loads(r.read().decode('utf-8'))
def side_of_sub(e): return e.get('fieldingTeam') or ('home' if e.get('halfBefore') == 'top' else 'away')
def our_side(g):
    t = g.get('teams') or {}
    return 'away' if re.search('成功|成大|我方|NCKU', str((t.get('away') or {}).get('name') or '')) else 'home'
def on(b, k): b = b or {}; return bool(b.get(k) or b.get(str(k)))

def game_cards(g, gid):
    out = {}; us = our_side(g); them = 'away' if us == 'home' else 'home'
    opp = short(((g.get('teams') or {}).get(them) or {}).get('name') or '')
    ev = g.get('events') or []; rb = {'home': 0, 'away': 0}; cur = {}
    for sd in ('home', 'away'):
        first = next((e for e in ev if e.get('type') == 'sub' and e.get('kind') == '投手更換' and side_of_sub(e) == sd and e.get('outPlayerName')), None)
        lu = ((g.get('teams') or {}).get(sd) or {}).get('lineup') or []
        tp = next((p for p in lu if p and p.get('pos') == 'P'), None)
        cur[sd] = first['outPlayerName'] if first else (tp['name'] if tp else '')
    def add(name, c):
        c.update({'opp': opp, 'date': str(g.get('date') or ''), 'gid': gid}); out.setdefault(pk(name), []).append(c)
    kst = 0; entry = {}; blown = set()   # 我方投手連續三振數；每位投手上場時的比分差與局數
    kinfo = {}
    def flush_k():
        # 連續三振（兩個以上）＝稀有：連兩K、三連K、四連K…
        nonlocal kst
        if kst >= 2: add(kinfo['p'], {'rar': 'r', 'lb': {2: '連兩K', 3: '三連K', 4: '四連K', 5: '五連K'}.get(kst, '%d連K' % kst), 'inn': kinfo['inn'], 'kind': 'pit', 'ei': kinfo['ei']})
        kst = 0
    first_p = cur.get(us)
    # 每一段登板：抓到幾個出局、失幾分（超過 2 局無失分＝稀有）
    nx = [j for j, x in enumerate(ev) if x.get('type') != 'sub']
    def outs_of(j):
        k = nx.index(j); e0 = ev[j]; ob = int(e0.get('outsBefore') or 0)
        if k + 1 < len(nx):
            e1 = ev[nx[k + 1]]
            if e1.get('inningBefore') == e0.get('inningBefore') and e1.get('halfBefore') == e0.get('halfBefore'): return max(0, int(e1.get('outsBefore') or 0) - ob)
        return max(0, 3 - ob)
    stint = {'p': cur.get(us), 'outs': 0, 'runs': 0, 'inn': '', 'ei': -1}
    def close_stint():
        s = stint
        if s['p'] and s['outs'] > 6 and s['runs'] == 0:
            ip = '%d%s' % (s['outs'] // 3, ('.%d' % (s['outs'] % 3)) if s['outs'] % 3 else '')
            add(s['p'], {'rar': 'r', 'lb': '%s 局無失分' % ip, 'inn': s['inn'], 'kind': 'pit', 'ei': s['ei']})
    for i, e in enumerate(ev):
        if e.get('type') == 'sub' and e.get('kind') == '投手更換':
            sd = side_of_sub(e); cur[sd] = e.get('inPlayerName') or cur.get(sd)
            if sd == us:
                close_stint(); stint.update({'p': cur[us], 'outs': 0, 'runs': 0, 'inn': '', 'ei': -1})
                flush_k(); entry[pk(cur[us])] = (rb[us] - rb[them], str(e.get('inningBefore') or '') + ('上' if e.get('halfBefore') == 'top' else '下'), i)
            continue
        if e.get('fieldingTeam') and e.get('pitcherName'): cur[e['fieldingTeam']] = e['pitcherName']
        inn = str(e.get('inningBefore') or '') + ('上' if e.get('halfBefore') == 'top' else '下')
        if e.get('fieldingTeam') == us and e.get('type') != 'sub':
            if pk(cur.get(us)) != pk(stint['p']): close_stint(); stint.update({'p': cur.get(us), 'outs': 0, 'runs': 0, 'inn': '', 'ei': -1})
            if not stint['inn']: stint['inn'] = inn
            stint['outs'] += outs_of(i); stint['runs'] += runs_of(e); stint['ei'] = i
        if e.get('type') == 'battedball' and e.get('battingTeam') == us and OUT.get(e.get('outcome')):
            o = e['outcome']; rbi = int(e.get('rbi') or 0)
            rar = 'l' if o == 'HR' else ('r' if o in ('2B', '3B', 'SH') or (o == 'SF' and rbi > 0) else None); lb = OUT[o]
            if rbi > 0:
                add_r = runs_of(e) or rbi
                if rb[us] <= rb[them] and rb[us] + add_r > rb[them]: rar = 'l'; lb += '・逆轉' if rb[us] < rb[them] else ('・先馳得點' if rb[us] == 0 else '・超前')
                elif rb[us] < rb[them] and rb[us] + add_r == rb[them]: rar = 'l'; lb += '・追平'
                lb += '（%d 打點）' % rbi
            if rar: add(e.get('batterName'), {'rar': rar, 'lb': lb, 'inn': inn, 'kind': 'bat', 'ei': i})
        if e.get('type') == 'pitch' and e.get('fieldingTeam') == us and e.get('finalOutcome') in ('三振看', '三振揮') and cur.get(us):
            b = e.get('basesBefore') or {}; risp = on(b, 2) or on(b, 3); outs = int(e.get('outsBefore') or 0)
            if on(b, 1) and on(b, 2) and on(b, 3): add(cur[us], {'rar': 'l', 'lb': '滿壘三振', 'inn': inn, 'kind': 'pit', 'ei': i})
            elif risp and outs == 2: add(cur[us], {'rar': 'l', 'lb': '關鍵三振・化解危機', 'inn': inn, 'kind': 'pit', 'ei': i})
            elif risp: add(cur[us], {'rar': 'r', 'lb': '得點圈三振', 'inn': inn, 'kind': 'pit', 'ei': i})
        # 連續三振：我方守備時，打席結束（三振／四壞／觸身／打進場內）
        if e.get('fieldingTeam') == us and cur.get(us):
            fo = e.get('finalOutcome') if e.get('type') == 'pitch' else None
            if fo in ('三振看', '三振揮'):
                if kst and pk(kinfo.get('p')) != pk(cur[us]): flush_k()
                if not kst: kinfo.update({'p': cur[us], 'inn': inn})
                kst += 1; kinfo['ei'] = i
            elif fo or e.get('type') == 'battedball': flush_k()
        if e.get('battingTeam') and e.get('type') != 'sub':
            rb[e['battingTeam']] += runs_of(e)
            if e['battingTeam'] == them and rb[us] <= rb[them] and pk(cur.get(us)) in entry: blown.add(pk(cur.get(us)))   # 上場後被追平或逆轉＝沒守住
    close_stint(); flush_k()
    # 救援成功：比賽結束、我方贏，最後一位投手不是先發，上場時領先 1～3 分；中途被追平但最後守住＝驚險關門
    last = pk(cur.get(us))
    if g.get('finished') and rb[us] > rb[them] and last and last != pk(first_p) and last in entry:
        lead, einn, ei = entry[last]
        if 1 <= lead <= 3: add(last, {'rar': 'l', 'lb': '驚險關門' if last in blown else '救援成功', 'inn': einn, 'kind': 'pit', 'ei': len(ev) - 1})
    return out

def main():
    lst = get({'action': 'list'}).get('games') or []
    games = [g for g in lst if str(g.get('date') or '') >= SINCE]
    data = {'built': datetime.datetime.now().isoformat(timespec='seconds'), 'since': SINCE, 'games': {}, 'cards': {}}
    for g in games:
        gid = g['gameId']; full = get({'action': 'latest', 'gameId': gid}).get('game')
        if not full: print('skip', gid); continue
        data['games'][gid] = g.get('updatedAt') or ''
        for name, cs in game_cards(full, gid).items(): data['cards'].setdefault(name, []).extend(cs)
        print(gid, g.get('date'), sum(len(v) for v in game_cards(full, gid).values()), 'cards')
    for v in data['cards'].values(): v.sort(key=lambda c: (c['date'], c['ei']), reverse=True)
    json.dump(data, open('cards.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('total', sum(len(v) for v in data['cards'].values()))

if __name__ == '__main__': main()
