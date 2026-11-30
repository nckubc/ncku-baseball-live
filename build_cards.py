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
    opp = ((g.get('teams') or {}).get(them) or {}).get('name') or ''
    ev = g.get('events') or []; rb = {'home': 0, 'away': 0}; cur = {}
    for sd in ('home', 'away'):
        first = next((e for e in ev if e.get('type') == 'sub' and e.get('kind') == '投手更換' and side_of_sub(e) == sd and e.get('outPlayerName')), None)
        lu = ((g.get('teams') or {}).get(sd) or {}).get('lineup') or []
        tp = next((p for p in lu if p and p.get('pos') == 'P'), None)
        cur[sd] = first['outPlayerName'] if first else (tp['name'] if tp else '')
    def add(name, c):
        c.update({'opp': opp, 'date': str(g.get('date') or ''), 'gid': gid}); out.setdefault(pk(name), []).append(c)
    for i, e in enumerate(ev):
        if e.get('type') == 'sub' and e.get('kind') == '投手更換':
            cur[side_of_sub(e)] = e.get('inPlayerName') or cur.get(side_of_sub(e)); continue
        if e.get('fieldingTeam') and e.get('pitcherName'): cur[e['fieldingTeam']] = e['pitcherName']
        inn = str(e.get('inningBefore') or '') + ('上' if e.get('halfBefore') == 'top' else '下')
        if e.get('type') == 'battedball' and e.get('battingTeam') == us and OUT.get(e.get('outcome')):
            o = e['outcome']; rbi = int(e.get('rbi') or 0)
            rar = 'l' if o == 'HR' else ('r' if o in ('2B', '3B', 'SH') or (o == 'SF' and rbi > 0) else None); lb = OUT[o]
            if rbi > 0:
                add_r = runs_of(e) or rbi
                if rb[us] <= rb[them] and rb[us] + add_r > rb[them]: rar = 'l'; lb += '・逆轉' if rb[us] < rb[them] else '・超前'
                elif rb[us] < rb[them] and rb[us] + add_r == rb[them]: rar = 'l'; lb += '・追平'
                lb += '（%d 打點）' % rbi
            if rar: add(e.get('batterName'), {'rar': rar, 'lb': lb, 'inn': inn, 'kind': 'bat', 'ei': i})
        if e.get('type') == 'pitch' and e.get('fieldingTeam') == us and e.get('finalOutcome') in ('三振看', '三振揮') and cur.get(us):
            b = e.get('basesBefore') or {}; risp = on(b, 2) or on(b, 3); outs = int(e.get('outsBefore') or 0)
            if on(b, 1) and on(b, 2) and on(b, 3): add(cur[us], {'rar': 'l', 'lb': '滿壘三振', 'inn': inn, 'kind': 'pit', 'ei': i})
            elif risp and outs == 2: add(cur[us], {'rar': 'l', 'lb': '關鍵三振・化解危機', 'inn': inn, 'kind': 'pit', 'ei': i})
            elif risp: add(cur[us], {'rar': 'r', 'lb': '得點圈三振', 'inn': inn, 'kind': 'pit', 'ei': i})
        if e.get('battingTeam') and e.get('type') != 'sub': rb[e['battingTeam']] += runs_of(e)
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
