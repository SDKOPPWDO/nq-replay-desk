# -*- coding: utf-8 -*-
"""
把 data.bin 轉成手機複盤用的輕量資料 mobile/replay.bin（+ mobile/version.json）

每天只保留：
  1K：台北 20:00 ～ 02:00（前面多帶 WARM 根，給均線暖身）
  5K：當天開盤（夏令 06:00／冬令 07:00）～ 02:00（前面多帶 WARM 根）
價格以 0.25 跳動點存成整數、收盤用差值，gzip 壓縮。

用法：
  python build_mobile.py                 （讀同資料夾的 data.bin，輸出到 mobile/）
  python build_mobile.py 路徑/data.bin 輸出資料夾
"""
import gzip, json, sys, os, hashlib, datetime

WARM = 600          # 均線最多可設 600 期
K1_START, END = 20 * 60, 2 * 60   # 台北 20:00、02:00
MIN_BARS = 300      # 1K 少於這個數量的日子（假日、半天）跳過
TICK = 4            # NQ 0.25 一跳 → ×4 變整數


def tm(ts):  # 以 07:00 為一天起點的分鐘數
    h, m = map(int, ts.split(':'))
    return (h * 60 + m - 420) % 1440


def is_dst(day):
    d = datetime.date.fromisoformat(day)
    y = d.year
    mar1 = datetime.date(y, 3, 1)
    start = mar1 + datetime.timedelta(days=(6 - mar1.weekday()) % 7 + 7)   # 3 月第二個星期日
    nov1 = datetime.date(y, 11, 1)
    end = nov1 + datetime.timedelta(days=(6 - nov1.weekday()) % 7)         # 11 月第一個星期日
    return start <= d < end


def pack(bars):
    """[ts分鐘, idx差, o, h, l, c 差] 攤平成一條整數陣列"""
    out = []
    pc = 0
    pidx = 0
    for b in bars:
        o, h, l, c = (round(b[k] * TICK) for k in 'ohlc')
        hh, mm = map(int, b['ts'].split(':'))
        out += [hh * 60 + mm,
                b['idx'] - pidx,
                o - pc, h - o, o - l, c - o]
        pc = c
        pidx = b['idx']
    return out


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else 'data.bin'
    outdir = sys.argv[2] if len(sys.argv) > 2 else 'mobile'
    data = json.loads(gzip.decompress(open(src, 'rb').read()))
    days = []
    for day in sorted(data):
        v = data[day]
        b1 = v.get('1k') or []
        b5 = v.get('5k') or []
        if not b1 or not b5:
            continue
        first_idx = b1[0]['idx']
        e = tm('02:00')
        s1 = tm('20:00')
        # 1K 視窗
        w1 = [i for i, x in enumerate(b1) if s1 <= tm(x['ts']) < e]
        if len(w1) < MIN_BARS:
            continue
        a1 = max(0, w1[0] - WARM)
        k1 = b1[a1:w1[-1] + 1]
        # 5K：只算當天（idx ≥ 當天第一根 1K）裡落在 歐盤～02:00 的
        # 5K：從當天開盤第一根（夏令 06:00／冬令 07:00）到 02:00
        oh, om = map(int, b1[0]['ts'].split(':'))
        o_min = oh * 60 + om
        def rel(ts):
            h, m = map(int, ts.split(':'))
            return (h * 60 + m - o_min) % 1440
        e_rel = (120 - o_min) % 1440
        w5 = [i for i, x in enumerate(b5) if x['idx'] >= first_idx and rel(x['ts']) < e_rel]
        if not w5:
            continue
        a5 = max(0, w5[0] - WARM)
        k5 = b5[a5:w5[-1] + 1]
        days.append({
            'd': day,
            'dst': 1 if is_dst(day) else 0,
            'w1': w1[0] - a1,          # 1K 視窗在陣列中的起點（前面是暖身）
            'w5': w5[0] - a5,
            'k1': pack(k1),
            'k5': pack(k5),
            'e5': [x['idx_end'] - x['idx'] for x in k5],
        })
    payload = json.dumps({'tick': TICK, 'days': days}, separators=(',', ':')).encode()
    blob = gzip.compress(payload, compresslevel=9, mtime=0)
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, 'replay.bin'), 'wb').write(blob)
    ver = hashlib.sha1(blob).hexdigest()[:12]
    json.dump({'version': ver, 'days': len(days),
               'range': [days[0]['d'], days[-1]['d']] if days else [],
               'updated_at': datetime.datetime.now().isoformat(timespec='seconds')},
              open(os.path.join(outdir, 'version.json'), 'w'), ensure_ascii=False, indent=1)
    print(f'手機資料完成：{len(days)} 天，{len(blob)/1024/1024:.1f} MB → {outdir}/replay.bin（版本 {ver}）')


if __name__ == '__main__':
    main()
