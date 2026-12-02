# 球員卡遊戲・線上對戰：設定備註

線上對戰是「非同步對戰」：
1. 每個人在球員卡遊戲的「線上對戰」按「上傳打線」，把自己現在的 9 棒＋先發投手（含能力值）存到雲端。
2. 別人在對手列表按「挑戰」，比賽在挑戰者自己的手機上一球一球跑，對方的打線由電腦操作。
3. 比賽結果寫回雲端，排行榜用勝場數排。

網站本身已經做好，只差 **Firebase 資料庫規則** 還沒開。沒開之前，頁面會顯示「雲端還沒開」，其他模式照常可以玩。

---

## 要做的事（球隊帳號，大約 3 分鐘）

1. 用 **nckubc@gmail.com** 登入 Firebase 主控台，進到專案 **ncku-baseball-live** → Realtime Database → 「規則」分頁。
2. 在最外層的 `"rules": { ... }` 裡面，**加上**下面這一段 `"deck"`（跟 `rooms`、`presence`、`live` 這些放在同一層）。
   **不要刪掉或改動原本的其他規則。** 記得在前一段的 `}` 後面補一個逗號。
3. 按「發布」。

```json
"deck": {
  "teams": {
    ".read": true,
    ".indexOn": ["t"],
    "$cid": {
      ".write": "!data.exists() || newData.child('k').val() === data.child('k').val()",
      ".validate": "$cid.length <= 24 && newData.hasChildren(['n','k','t','ovr','lu']) && newData.child('n').isString() && newData.child('n').val().length >= 1 && newData.child('n').val().length <= 12 && newData.child('k').isString() && newData.child('k').val().length >= 16 && newData.child('k').val().length <= 40 && newData.child('t').val() === now && newData.child('ovr').isNumber() && newData.child('ovr').val() >= 0 && newData.child('ovr').val() <= 99 && newData.child('lu').isString() && newData.child('lu').val().length <= 4000 && (!newData.child('tn').exists() || (newData.child('tn').isString() && newData.child('tn').val().length >= 1 && newData.child('tn').val().length <= 12))"
    }
  },
  "res": {
    ".read": true,
    ".indexOn": ["t"],
    "$id": {
      ".write": "!data.exists() && newData.exists()",
      ".validate": "newData.hasChildren(['a','b','w','s','t']) && newData.child('a').isString() && newData.child('a').val().length <= 24 && newData.child('b').isString() && newData.child('b').val().length <= 24 && newData.child('w').isString() && newData.child('w').val().matches(/^(a|b|d)$/) && newData.child('s').isString() && newData.child('s').val().length <= 8 && newData.child('t').val() === now && (!newData.child('an').exists() || (newData.child('an').isString() && newData.child('an').val().length <= 12)) && (!newData.child('bn').exists() || (newData.child('bn').isString() && newData.child('bn').val().length <= 12))"
    }
  }
}
```

發布後，打開 https://nckubc.github.io/ncku-baseball-live/deck.html → 線上對戰，按「上傳打線」，看到「已上傳你的打線」就是成功了。

---

## 資料長什麼樣子

| 位置 | 內容 |
|---|---|
| `/deck/teams/<cid>` | 一個人的雲端隊伍。`n` 暱稱（跟直播聊天室同一個）、`tn` 隊名（1～12 字）、`k` 這台裝置的鑰匙、`t` 上傳時間、`ovr` 球隊總評、`lu` 打線快照（JSON 字串：9 位打者＋1 位投手的名字和 8 項能力） |
| `/deck/res/<自動編號>` | 一場比賽結果。`a` 挑戰者、`b` 被挑戰者、`an`/`bn` 雙方暱稱、`w` 誰贏（a／b／d＝平手）、`s` 比分、`t` 時間 |

- `cid` 跟直播頁的線上人數用的是同一個裝置代號（`live_cid`）。
- 只放比賽結果算出來的能力值，**沒有**球種、落點等戰術資料。

## 已知限制（之後可以再加強）

- **鑰匙只擋一般誤改**：每台裝置第一次上傳時產生一把鑰匙，之後只有同一把鑰匙能更新同一支隊伍。但鑰匙存在公開可讀的資料裡，真的有心的人還是改得到。要嚴格的話，要改用 Firebase 匿名登入（Authentication），規則改成 `auth.uid === $cid`。
- **能力值是自己上傳的**：理論上有人可以改程式上傳超強的能力。規則有限制總評 0～99、資料長度，但沒辦法驗證每一項能力。之後可以改成「只上傳球員名字和卡片編號，能力由網站重新計算」。
- **比賽在挑戰者手機上跑**：結果也是挑戰者寫的，同樣只能擋一般誤用。
- **換裝置不會跟著走**：抽到的卡和打線存在那台手機的瀏覽器裡（localStorage）。
- **清資料**：要清掉所有線上隊伍或戰績，到 Firebase 主控台直接刪 `/deck/teams` 或 `/deck/res` 就好，不會影響直播、球員角落和比賽紀錄。

## 賽後分享（/deck/share）

比完賽在結算畫面按「分享這場」，會把比分、每局得分、打擊和投球成績縮成一筆存到 `/deck/share/<自動編號>`（只能新增、不能修改），線上模式的「賽後分享」分頁讀最新 60 筆。
規則已經加在 `deck` 裡、跟 `res` 同一層：

```json
"share": {
  ".read": true,
  ".indexOn": ["t"],
  "$id": {
    ".write": "!data.exists() && newData.exists()",
    ".validate": "newData.hasChildren(['n','m','o','s','w','d','t']) && newData.child('n').isString() && newData.child('n').val().length >= 1 && newData.child('n').val().length <= 12 && newData.child('m').isString() && newData.child('m').val().matches(/^(road|quick|online)$/) && newData.child('o').isString() && newData.child('o').val().length <= 16 && newData.child('s').isString() && newData.child('s').val().length <= 8 && newData.child('w').isString() && newData.child('w').val().matches(/^(w|l|d)$/) && newData.child('d').isString() && newData.child('d').val().length <= 6000 && newData.child('t').val() === now && (!newData.child('tn').exists() || (newData.child('tn').isString() && newData.child('tn').val().length <= 12)) && (!newData.child('c').exists() || (newData.child('c').isString() && newData.child('c').val().length <= 24))"
  }
}
```

欄位：`n` 暱稱、`tn` 隊名、`c` 裝置代號、`m` 模式（road 冠軍之路／quick 快速對戰／online 線上對戰）、`o` 對手、`s` 比分、`w` 勝敗和（w／l／d）、`d` 賽後總結（JSON 字串：每局得分、打擊、投球、陣容組合）、`t` 時間。內容都是遊戲模擬出來的成績，沒有真實比賽的球種、落點。要清掉就直接刪 `/deck/share`。

## 相關檔案

- `deck.html`：球員卡遊戲網頁。線上對戰的程式在「線上對戰（非同步）」那一段，最上面有註解。
- `deck.json`：卡片和球員能力資料，由 `build_deck.py` 產生（有新比賽時重跑一次）。
- `crop_regions.json`：每張照片的臉和細節位置，`img_hd/`：AI 放大的球員照片。
