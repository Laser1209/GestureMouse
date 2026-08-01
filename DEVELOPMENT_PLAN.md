---
title: GestureMouse 鎵嬪娍鎺у埗鐢佃剳 鈥?瀹屾暣寮€鍙戣鍒?date: 2026-08-01
tags:
  - project
  - development-plan
  - poc
status: approved
version: 1.0
---

# GestureMouse 鎵嬪娍鎺у埗鐢佃剳 鈥斺€?瀹屾暣寮€鍙戣鍒?
## 0. 鍐崇瓥鎽樿

| 鍐崇瓥椤?| 缁撹 | 鐞嗙敱 |
|---|---|---|
| 椤圭洰瀹氫綅 | **鎶€鏈彲琛屾€ф帰绱紙POC / 婕旂ず demo锛?* | 楠岃瘉"鎵嬫満鎽勫儚澶?+ 鍒嗗竷寮忔帹鐞?+ 妗岄潰鍙犲眰"鏂瑰悜鏄惁鎴愮珛 |
| 杩愯鐜 | **绾湰鍦?* | 鍏ㄩ儴澶勭悊鍦ㄦ湰鏈哄畬鎴愶紝闆朵簯绔緷璧栵紝鏁版嵁涓嶅嚭璁惧 |
| 鍟嗕笟妯″紡 | **闈炲晢涓氭帰绱?* | 涓嶆秹鍙婂晢鐢ㄦ巿鏉冭€冮噺锛孏PL 绫讳緷璧栨棤鍐茬獊 |
| 寮€婧愯鍒?| **椤圭洰鏈綋寮€婧?*锛屽缓璁?MIT 鎴?Apache 2.0 | 涓庣幇鏈?GitHub 椤圭洰褰㈡垚宸紓鍖栵紝濉ˉ"鍒嗗竷寮忔墜鍔挎帶鍒?鐢熸€佺┖鐧?|
| 鎺ㄧ悊浣嶇疆 | **PC 绔帹鐞?* | PC 鎬ц兘鍏呰锛孧ediaPipe Python 瀹樻柟 Task 鎴愮啛 |
| 瑙嗛浼犺緭 | **ADB 鎺ㄦ祦**锛堣嚜鐮旂簿绠€鍗忚锛屽€熼壌 scrcpy 鍗忚鎬濊矾锛?| 鍏?Root銆佷笉鐙崰鎽勫儚澶撮€氶亾銆佸欢杩?5-10ms銆佹墜鏈轰粛鍙湰鍦伴瑙?Overlay |
| 鎵嬮儴妯″瀷 | **MediaPipe Tasks Vision GestureRecognizer**锛圥C Python锛?| 瀹樻柟缁存姢銆?1 鍏抽敭鐐?+ 7 棰勫畾涔夋墜鍔裤€丄pache 2.0锛屼紭浜庤嚜璁ā鍨?|
| 鎷栧熬娓叉煋 | **PyQt6 閫忔槑缃《绐楀彛**锛圦Painter锛?| 涓?PC Server 鍚屾爤锛屽紑鍙戝揩锛涘垎灞傜獥鍙?+ 榧犳爣閫忎紶婊¤冻鍙犲眰闇€姹?|
| 榧犳爣娉ㄥ叆 | **pynput锛堝簳灞?SendInput锛?* | 鏃ュ父鍔炲叕/婕旂ず鏃犳娴嬮棶棰?|
| 鑼冨洿鐣屽畾 | **MVP锛氬浐瀹?USB + ADB 鎺ㄦ祦鍗曢€氶亾** | WiFi 灞€鍩熺綉 / USB 鍏变韩缃戠粶 / 钃濈墮銆佽闊冲姪鎵嬨€佽嚜璁粌妯″瀷銆佸璁惧鏈疆鍏ㄩ儴涓嶅仛 |

> 涓庝袱浠芥枃妗ｇ殑鍏崇郴锛氬師鏂囨。涓恒€屾墜鏈虹渚ф帹鐞?+ TCP JSON 鎸囦护锛圵iFi/USB 鍏变韩缃戠粶/钃濈墮锛夈€?> 鏋舵瀯銆傛湰娆℃寜鏃㈠畾閫夊瀷鍗囩骇涓恒€屾墜鏈?USB 鎺ㄨ棰戞祦 鈫?PC 鎺ㄧ悊 鈫?PC 鎺у埗 + 鍥炰紶鍏抽敭鐐?鈫?鎵嬫満娓叉煋
> Overlay銆嶃€傛枃妗ｄ腑鐨勭姸鎬佹満銆佹墜鍔挎槧灏勮〃銆丣SON 琛屽崗璁€乸ynput銆丒MA/姝诲尯鏂规鍏ㄩ儴缁ф壙澶嶇敤锛?> 浠呰縼绉昏繍琛屼綅缃苟鏂板瑙嗛閾捐矾銆?
---

## 1. 椤圭洰瀹氫綅

- **鐩爣**锛氬畬鎴愪竴涓彲婕旂ず鐨勬渶灏忓彲鐢?demo锛岄獙璇?鐢ㄦ墜鏈烘憚鍍忓ご闅旂┖鎺у埗鐢佃剳榧犳爣 + 娉ㄨ杞ㄨ抗鎷栧熬
  瑙嗚鍙嶉"杩欎竴鏂瑰悜鐨勫彲琛屾€т笌浣撻獙锛屼负鍚庣画寮€婧愭帹骞挎彁渚涗緷鎹€?- **绾湰鍦扮害鏉?*锛氭墜鏈烘帹娴併€丳C 鎺ㄧ悊銆佹闈㈡覆鏌撳潎鍦ㄦ湰鍦伴棴鐜紝**鏂綉鐘舵€佷笅鍏ㄩ摼璺彲鐢?*锛堝垪鍏?  闃舵 5 楠屾敹椤癸級銆?- **闈炲晢涓氭帰绱?*锛氫笉杩芥眰鍟嗗搧鍖栵紝浼樺厛蹇€熼獙璇併€佷繚鎸佹灦鏋勬竻鏅般€佷究浜庝粬浜哄鐜颁笌鍙備笌銆?- **寮€婧愭効鏅?*锛氫互 MIT / Apache 2.0 寮€婧愶紝璁?鍒嗗竷寮忔墜鍔挎帶鍒?鎴愪负涓€涓彲澶嶇敤鐨勫紑婧愭柟妗堛€?
---

## 2. 绯荤粺鏋舵瀯

### 2.1 鎬讳綋鏋舵瀯鍥?
```mermaid
graph TB
    subgraph "馃摫 Android 鎵嬫満锛圲SB 鏁版嵁绾匡級"
        A1["Camera2 API<br/>720p/30fps 閲囬泦"] --> A2["MediaCodec H.264 纭紪<br/>Baseline/浣庡欢杩?]
        A2 --> A3["LocalServerSocket<br/>鎺ㄦ祦鏈嶅姟 :27183"]
        B1["棰勮 SurfaceView<br/>+ 楠ㄩ Overlay"]
        B2["KeypointClient<br/>adb reverse 鍥炰紶鎺ユ敹"] --> B1
    end

    subgraph "馃捇 Windows 鐢佃剳"
        C1["adb forward 闅ч亾<br/>鎺ユ敹 H.264 娴?] --> C2["PyAV 瑙ｇ爜<br/>h264鈫扲GB 甯?]
        C2 --> C3["MediaPipe GestureRecognizer<br/>21 鍏抽敭鐐?+ 鎵嬪娍鍒嗙被"]
        C3 --> C4["GestureMapper<br/>鍧愭爣鏄犲皠+婊ゆ尝+姝诲尯+鐘舵€佹満"]
        C4 --> C5["pynput<br/>榧犳爣娉ㄥ叆"]
        C4 --> C6["KeypointServer :5100<br/>鍥炰紶鍏抽敭鐐?adb reverse)"]
        C4 --> C7["PyQt6 閫忔槑缃《绐楀彛<br/>鍦嗙幆鍏夋爣 + 娉ㄨ杞ㄨ抗鎷栧熬"]
    end

    A3 -- "adb forward<br/>H.264 娴? --> C1
    C6 -- "adb reverse<br/>JSON 鍏抽敭鐐? --> B2

    style A1 fill:#4CAF50,color:#fff
    style C3 fill:#2196F3,color:#fff
    style C5 fill:#FF9800,color:#fff
    style C7 fill:#9C27B0,color:#fff
```

### 2.2 鏁版嵁娴佹椂搴忥紙鍗曞抚锛?
```mermaid
sequenceDiagram
    participant Cam as Camera2
    participant Enc as MediaCodec
    participant Tn as adb闅ч亾
    participant Dec as PyAV
    participant MP as MediaPipe
    participant Map as GestureMapper
    participant OV as PyQt6 Overlay
    participant M as pynput
    participant R as KeypointServer

    Cam->>Enc: 涓€甯?YUV (瀹炴椂)
    Enc->>Tn: H.264 Annex-B NAL
    Tn->>Dec: (USB 杞彂, ~2ms)
    Dec->>MP: RGB 甯?(BGR鈫扲GB)
    MP->>MP: 鎺ㄧ悊 (~20ms)
    MP->>Map: 21鍏抽敭鐐?鎵嬪娍
    Map->>Map: 骞虫粦+姝诲尯+鐘舵€佹満
    Map->>OV: 鍏夋爣鍧愭爣(瀹炴椂)
    OV->>OV: 鏇存柊鍦嗙幆+鎷栧熬
    Map->>M: 榧犳爣鎸囦护
    Map->>R: JSON 鍏抽敭鐐硅
    R->>Tn: (adb reverse)
    Tn-->>Enc: 鎵嬫満绔敹鍒板叧閿偣鈫掓覆鏌?Overlay
```

### 2.3 鐩綍缁撴瀯

```
GestureMouse/
鈹溾攢鈹€ android-app/                      # 鎺ㄦ祦 + 棰勮 + Overlay App锛圞otlin锛?鈹?  鈹溾攢鈹€ app/src/main/java/com/gesturemouse/
鈹?  鈹?  鈹溾攢鈹€ MainActivity.kt           # UI + 杩炴帴绠＄悊
鈹?  鈹?  鈹溾攢鈹€ cam/Camera2Streamer.kt    # 鐩告満鍙岃緭鍑?棰勮+缂栫爜)
鈹?  鈹?  鈹溾攢鈹€ media/H264Encoder.kt      # MediaCodec 纭紪灏佽
鈹?  鈹?  鈹溾攢鈹€ tunnel/StreamServer.kt    # LocalServerSocket 鎺ㄦ祦
鈹?  鈹?  鈹溾攢鈹€ tunnel/KeypointClient.kt  # adb reverse 鍏抽敭鐐规帴鏀?鈹?  鈹?  鈹斺攢鈹€ overlay/SkeletonOverlayView.kt  # 21鐐归楠肩粯鍒?鈹溾攢鈹€ pc/
鈹?  鈹溾攢鈹€ server/                       # PC 涓绘湇鍔★紙Python锛?鈹?  鈹?  鈹溾攢鈹€ main.py                   # 鍏ュ彛 + 绾跨▼缂栨帓
鈹?  鈹?  鈹溾攢鈹€ adb_tunnel.py             # forward/reverse 绠＄悊
鈹?  鈹?  鈹溾攢鈹€ video_decoder.py          # PyAV h264 瑙ｇ爜
鈹?  鈹?  鈹溾攢鈹€ hand_tracker.py           # MediaPipe 鎺ㄧ悊
鈹?  鈹?  鈹溾攢鈹€ gesture_mapper.py         # 鏄犲皠+婊ゆ尝+姝诲尯+鐘舵€佹満
鈹?  鈹?  鈹溾攢鈹€ mouse_controller.py       # pynput 娉ㄥ叆
鈹?  鈹?  鈹斺攢鈹€ keypoint_server.py        # 鍏抽敭鐐瑰洖浼犳湇鍔?鈹?  鈹斺攢鈹€ overlay/
鈹?      鈹斺攢鈹€ gaze_overlay.py           # PyQt6 鍦嗙幆+鎷栧熬绐楀彛
鈹溾攢鈹€ config/
鈹?  鈹溾攢鈹€ gesture_map.json              # 鑷畾涔夋墜鍔挎槧灏?鈹?  鈹斺攢鈹€ overlay.json                  # 鎷栧熬娓叉煋鍙傛暟
鈹溾攢鈹€ requirements.txt
鈹溾攢鈹€ README.md                         # 蹇€熼儴缃茶鏄?鈹溾攢鈹€ LICENSE                           # MIT / Apache 2.0
鈹斺攢鈹€ DEVELOPMENT_PLAN.md
```

---

## 3. 瑙嗛娴佷紶杈撴柟妗堬紙ADB 鎺ㄦ祦锛?
### 3.1 鏂规瀵规瘮涓庨€夊瀷

| 缁村害 | ADB 鎺ㄦ祦锛堥€夊畾锛?| UVC 铏氭嫙鎽勫儚澶?| USB 缃戠粶鍏变韩 TCP |
|---|---|---|---|
| 鍏?Root | 鉁?| 闇€ App 鏀寔 | 鉁?|
| 鎽勫儚澶寸嫭鍗?| 鍚︼紙鎵嬫満鍙湰鍦伴瑙?Overlay锛?| 鏄紙鐙崰鍐茬獊锛?| 鍚?|
| 寤惰繜 | 5-10ms | 30-60ms | 5-10ms |
| 甯х巼 | 30-60fps | 鍙?UVC 瑙勬牸闄愬埗 | 30fps |
| 瑙ｇ爜绔泦鎴?| 鑷畾涔夊崗璁?| DirectShow/OpenCV 鐩存帴 | 闇€鑷鎺ㄦ祦 |
| 缁撹 | **鎺ㄨ崘** | 澶囬€?| 涓嶇敤浜庤棰?|

**閫夊畾鍘熷洜**锛欰DB 鎺ㄦ祦鏄?scrcpy 楠岃瘉杩囩殑鎴愮啛璺緞锛圲SB 2.0 鍗冲彲鎵胯浇 720p@30fps 鈮?8Mbps锛夛紝
涓旀墜鏈虹鎽勫儚澶翠笉琚嫭鍗狅紝鍙悓鏃跺畬鎴愭湰鍦伴瑙堜笌 Overlay 娓叉煋锛屽畬缇庡鍚堥渶姹傘€?
### 3.2 鍙屽悜闅ч亾璁捐

```mermaid
graph LR
    subgraph PC
        P1["鏈湴 :27183 杩炴帴鐐?]
        P2["鏈湴 :5100 鏈嶅姟绔?]
    end
    subgraph 鎵嬫満
        D1["LocalServerSocket :27183"]
        D2["杩炴帴 127.0.0.1:5100"]
    end
    P1 -- "adb forward tcp:27183 tcp:27183" --> D1
    D2 -- "adb reverse tcp:5100 tcp:5100" --> P2
```

- **涓婅锛堣棰戯級**锛氭墜鏈?`LocalServerSocket` 鐩戝惉 鈫?PC 鎵ц `adb forward` 鍚庤繛鎺ワ紝H.264 娴佸崟鍚戞祦鍔?- **涓嬭锛堝叧閿偣锛?*锛歅C `keypoint_server` 鐩戝惉 127.0.0.1:5100 鈫?鎵嬫満鎵ц `adb reverse` 鍚庤繛鎺ワ紝
  PC 姣忓抚鎺ㄩ€佷竴鏉?JSON 琛?- 澶氳澶囨椂閫氳繃 `adb -s <serial>` 鎸囧畾

### 3.3 鎺ㄦ祦鍗忚锛堣嚜鐮旓紝浠呭€熼壌 scrcpy 鍗忚璁捐鎬濊矾锛?
> 鑷爺瀹炵幇锛屼笉寮曠敤 scrcpy-server 浠ｇ爜锛岄伩鍏?GPL 浼犳煋锛屼繚鎸侀」鐩鍙瘉骞插噣銆?
```
杩炴帴寤虹珛鍚庢墜鏈哄厛鍙戦€侊細
  [1B 鍗忚鐗堟湰] [4B 瀹絔 [4B 楂榏 [4B 缂栫爜鍚嶉暱] [缂栫爜鍚?utf-8]
  [4B 闀垮害][SPS+PPS 鍚堝苟鍖匽          鈫?MediaCodec BUFFER_FLAG_CODEC_CONFIG
涔嬪悗姣忓抚锛?  [4B PTS(寰)] [4B NAL闀垮害] [NAL鏁版嵁]   鈫?Annex-B 鏍煎紡
```

**缂栫爜鍙傛暟锛堜綆寤惰繜浼樺寲锛?*锛?- `video/avc`锛?20脳1280 鎴?640脳480锛宍COLOR_FormatSurface` 鐩撮€?- 鐮佺巼 6-8Mbps锛屽抚鐜?30fps锛宍KEY_I_FRAME_INTERVAL=1`
- `KEY_LOW_LATENCY=1`锛圓PI 30+锛夛紝Baseline Profile 鍏抽棴 B 甯ч伩鍏嶈В鐮佷贡搴?
### 3.4 瑙ｇ爜绛栫暐锛圥C锛?
- 棣栭€?**PyAV**锛歚av.open(socket.makefile('rb'), format='h264')` 鐩存帴瑙?Annex-B锛岄€愬抚
  `frame.to_ndarray()` 寰?BGR
- 鍏滃簳锛歚ffmpeg -i pipe:0 -f rawvideo -pix_fmt bgr24 pipe:1` 瀛愯繘绋嬬閬?- 钀藉抚绛栫暐锛氳В鐮佺嚎绋嬪彧淇濈暀鏈€鏂板抚渚涙帹鐞嗙嚎绋嬭鍙栵紙`queue(maxsize=1)` 瑕嗙洊寮忥級锛岄伩鍏嶉槦鍒楀爢绉?  瀵艰嚧寤惰繜鏀惧ぇ

---

## 4. 鎵嬮儴璇嗗埆妯″瀷閫夊瀷

| 鏂规 | 鍏抽敭鐐?| 鎵嬪娍鍒嗙被 | 缁存姢搴?| 璁稿彲 | 缁撹 |
|---|---|---|---|---|---|
| **MediaPipe GestureRecognizer**锛堥€夊畾锛?| 21 鐐?| 7 绉嶉瀹氫箟 | Google 瀹樻柟 | Apache 2.0 | **鎺ㄨ崘** |
| MediaPipe Hands锛堜粎鎵嬮儴鍏抽敭鐐癸級 | 21 鐐?| 闇€鑷爺鍑犱綍鍒ゅ畾 | Google 瀹樻柟 | Apache 2.0 | 闇€鑷畾涔夋墜鍔挎椂鐨勯檷绾ц矾寰?|
| 鑷畾涔?CNN 妯″瀷 | 鑷畾 | 鑷畾 | 闇€璁粌鏁版嵁+鏍囨敞 | 鑷畾 | 鎴愭湰楂橈紝鍒濇湡涓嶉噰鐢?|

**閫夊畾鐞嗙敱**锛氫笌鏂囨。鎶€鏈爤涓€鑷达紱PC 绔?Python Task API 寮€绠卞嵆鐢紝杈撳嚭 `landmarks`锛堝綊涓€鍖?21 鐐癸級+ `gestures`锛堢被鍒?缃俊搴︼級+ `handedness`锛屾弧瓒?21 鐐归楠煎洖浼犱笌鎵嬪娍鏄犲皠鍙岄噸闇€姹傘€?
**鎬ц兘棰勭畻**锛欳PU 鎺ㄧ悊 20-30ms/甯э紱蹇呰鏃跺惎鐢?GPU delegate 鎴栭檷鑷?480p 杈撳叆鍘嬪埌 <15ms銆?涓庤棰戣В鐮併€佹覆鏌撳苟琛岀绾匡紝绔埌绔洰鏍?<80ms锛圲SB 閾捐矾锛夈€?
---

## 5. 鍧愭爣鏄犲皠绠楁硶锛堝惈灞忓箷姣斾緥閫傞厤锛?
### 5.1 鎺у埗鐐归€夊彇
- 榛樿鍙?**椋熸寚鎸囧皷锛坙andmark 8锛?* 涓哄厜鏍囨帶鍒剁偣锛堜笌鏂囨。涓€鑷达級锛涢厤缃寲鍙敼涓烘墜鑵曪紙0 鍙凤級绛?
### 5.2 灞忓箷姣斾緥閫傞厤锛坅spect-fit锛?```
k = min(W_screen / W_frame, H_screen / H_frame)
鍋忕Щ offset_x = (W_screen - W_frame路k) / 2
鏄犲皠: P_screen.x = (x路W_frame路k) + offset_x
      P_screen.y = (y路H_frame路k) + offset_y
```
淇濊瘉鐢婚潰绛夋瘮閾烘弧灞忓箷銆佷笉鐣稿彉锛屽渾鐜湪灞忓箷涓婂缁堜负姝ｅ渾銆傛彁渚涖€岄潪绛夋瘮鎷変几銆嶅閫夊紑鍏炽€?
### 5.3 涓ょ鏄犲皠妯″紡锛堟牳蹇冮渶姹傦級
- **缁濆妯″紡**锛堥粯璁わ紝鏂囨。閫昏緫锛夛細褰掍竴鍖栧潗鏍囩洿鎺ユ槧灏勫埌灞忓箷鈥斺€旀墜鍒扮敾闈㈣竟缂橈紝鍏夋爣鍒板睆骞曡竟缂?- **鐩稿/澧為噺妯″紡**锛堥渶姹?鎵嬬Щ鍔ㄥ灏戯紝鍦嗙幆鍚屾瘮渚嬬Щ鍔ㄥ灏?锛夛細
  ```
  螖P = 螖hand_norm 脳 gain 脳 k      (gain 榛樿 2.0锛屽彲璋?
  P_cur = clamp(P_prev + 螖P, 灞忓箷鑼冨洿)
  ```
  鍏夋爣鎸夌墿鐞嗕綅绉绘瘮渚嬫粦鍔紝閫傚悎"鎺ㄥ渾鐜湪妗岄潰涓婃粦"鐨勭洿瑙夋搷鎺ф劅

### 5.4 骞虫粦涓庢鍖猴紙缁ф壙鏂囨。锛?- EMA 骞虫粦 伪=0.6锛涙鍖洪槇鍊?0.5%锛堟护鎵嬮儴鑷劧鎶栧姩锛?- 鎵嬫寔鎵嬫満鍦烘櫙寤鸿灏嗘鍖烘彁鑷?1%锛屽苟鍦ㄧ浉瀵规ā寮忎笅瀵?螖 澧炲姞鏈€灏忔闀块棬妲?
### 5.5 闀滃儚涓庢棆杞牎姝?- 鍓嶇疆鎽勫儚澶撮渶闀滃儚澶勭悊锛沗ImageReader` 杈撳嚭鎸変紶鎰熷櫒鏂瑰悜鏃嬭浆鑷崇珫灞忓潗鏍囷紝鍚﹀垯 x 杞村弽鍚戝鑷?  鍏夋爣宸﹀彸棰犲€掋€傛鐐瑰垪鍏ラ獙璇佹竻鍗?
---

## 6. 榧犳爣浜嬩欢娉ㄥ叆鏂瑰紡锛圵indows API锛?
| 鎿嶄綔 | 瀹炵幇 | 璇存槑 |
|---|---|---|
| 绉诲姩 | `mouse.position = (x, y)` | pynput 搴曞眰 `SetCursorPos` |
| 鍗曞嚮 | `mouse.click(Button.left)` | 鎸変笅+閲婃斁 |
| 鍙屽嚮 | `mouse.click(Button.left, 2)` | |
| 鍙抽敭 | `mouse.click(Button.right)` | |
| 鎷栨嫿 | `press 鈫?move鈥?鈫?release` | 涓夋鍗忚 |
| 婊氬姩 | `mouse.scroll(0, dy)` | 椋熸寚 Y 浣嶇Щ鏄犲皠 |

- 棣栭€?pynput锛堟部鐢ㄦ枃妗ｏ級锛涘閫?`ctypes` 鐩磋皟 `user32.SendInput` 浠ュ幓渚濊禆
- **妫€娴嬮闄╄竟鐣?*锛堝紩鐢ㄨ皟鐮旀枃妗ｇ粨璁猴級锛歋endInput 浜嬩欢甯?`LLMHF_INJECTED` 鏍囧織锛屾櫘閫氬簲鐢?
  鍔炲叕/婕旂ず涓嶅彈褰卞搷锛?*鍕跨敤浜庡弽浣滃紛娓告垙**銆傞」鐩畾浣嶄负杈呭姪杈撳叆宸ュ叿鑰岄潪鍙嶆娴嬪伐鍏?
---

## 7. 鎵嬪娍璇嗗埆涓庣姸鎬佹満

### 7.1 鎵嬪娍鈫掑姩浣滆〃锛堟部鐢ㄦ枃妗?搂7锛孭C 绔垽瀹氾級

| 鎵嬪娍 | 妫€娴嬫柟寮?| 榧犳爣鍔ㄤ綔 | 瑙﹀彂鏉′欢 | 鎸佺画琛屼负 |
|---|---|---|---|---|
| 鈽濓笍 浠呴鎸囦几鐩?| `Pointing_Up` | 绉诲姩鍏夋爣 | 椋熸寚 TIP 瀹炴椂鏄犲皠 | 鎸佺画 move |
| 馃 鎷囨寚+椋熸寚鎹忓悎 | 涓ゆ寚 TIP 璺濈 < 闃堝€?| 宸﹂敭鍗曞嚮 | 鎹忓悎鐬棿锛堢姸鎬佽穬杩侊級 | 瑙﹀彂涓€娆?|
| 馃 鎸佺画鎹忓悎绉诲姩 | 鎹忓悎 + 鎸佺画 > 300ms | 鎷栨嫿 | 鎸佺画鎹忓悎涓?| drag_move |
| 鉁岋笍 椋熸寚+涓寚浼哥洿骞舵嫝 | `Victory` + 璺濈鍒ゅ畾 | 鍙抽敭鍗曞嚮 | 涓ゆ寚骞舵嫝鐬棿 | 瑙﹀彂涓€娆?|
| 馃枑锔?浜旀寚寮犲紑 | `Open_Palm` | 蹇界暐 | 浠绘剰 | 涓嶅彂閫佹寚浠?|
| 鉁?鎻℃嫵 | `Closed_Fist` | 鍙屽嚮 | 鎻℃嫵鐬棿 | 瑙﹀彂涓€娆?|
| 猬嗭笍猬囷笍 椋熸寚鍨傜洿绉诲姩 | 椋熸寚 TIP Y 鍙樺寲 | 婊氬姩 | Y 鍙樺寲閲?鈮?闃堝€?| 鎸佺画 scroll |

### 7.2 瀹归敊鏈哄埗锛堥槻璇Е锛?- **杩炵画甯х‘璁?*锛氭墜鍔块』杩炵画 N=3 甯ф弧瓒虫墠绠楃敓鏁堬紙鐬椂浜嬩欢锛?- **闃堝€兼粸鍥?*锛氭崗鍚堣繘鍏ラ槇鍊?< 閫€鍑洪槇鍊硷紙濡傝繘鍏?0.08锛岄€€鍑?0.12锛屽綊涓€鍖栬窛绂伙級锛岄伩鍏嶄复鐣屾姈鍔ㄥ弽澶嶈Е鍙?- **瓒呮椂澶嶄綅**锛氭墜鍔夸繚鎸佽秴鏃讹紙濡?5s锛夎嚜鍔ㄥ洖 IDLE锛岄槻鍗℃
- **缃俊搴﹂棬妲?*锛氬垎绫荤疆淇″害 鈮?0.6 鎵嶉噰绾筹紱浣庝簬闃堝€兼寜"鏃犳墜鍔?澶勭悊

### 7.3 鐘舵€佹満

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> POINTING: 椋熸寚浼哥洿(杩炵画3甯?
    POINTING --> IDLE: 鏀跺洖/瓒呮椂
    IDLE --> PINCHING: 涓ゆ寚璺濈<杩涘叆闃堝€?    PINCHING --> CLICK: 鎹忓悎鐬棿(浠?娆?
    CLICK --> PINCHING
    PINCHING --> DRAGGING: 鎸佺画>300ms
    DRAGGING --> PINCHING: 浠嶅湪鎹忓悎
    PINCHING --> IDLE: 鏉惧紑(>閫€鍑洪槇鍊?
    IDLE --> RIGHT_CLICK: Victory骞舵嫝(杩炵画3甯?
    RIGHT_CLICK --> IDLE
    IDLE --> DOUBLE: Closed_Fist(杩炵画3甯?
    DOUBLE --> IDLE
    IDLE --> SCROLLING: 椋熸寚Y浣嶇Щ鈮ラ槇鍊?    SCROLLING --> IDLE: 浣嶇Щ鎭㈠
```

### 7.4 鑷畾涔夋墜鍔挎槧灏?`config/gesture_map.json`锛?```json
{
  "gestures": [
    {"name": "Pointing_Up", "action": "move",        "enabled": true, "params": {"mode": "absolute"}},
    {"name": "pinch",       "action": "click",        "enabled": true, "params": {"button": "left", "enter": 0.08, "exit": 0.12}},
    {"name": "Closed_Fist", "action": "double_click", "enabled": true}
  ],
  "smoothing_alpha": 0.6,
  "dead_zone": 0.01,
  "rel_gain": 2.0
}
```
杩愯鏃剁儹鍔犺浇锛屾棤闇€閲嶇紪璇戙€?
---

## 8. 鎷栧熬娓叉煋鏂规锛圥yQt6 閫忔槑缃《绐楀彛锛?
### 8.1 绐楀彛绫诲瀷
- `Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput` +
  `setAttribute(WA_TranslucentBackground)`
- `WindowTransparentForInput` 淇濊瘉榧犳爣浜嬩欢绌块€忥紙鐐瑰嚮涓嶆尅妗岄潰鎿嶄綔锛?- 瑕嗙洊鏁翠釜铏氭嫙妗岄潰锛坄QApplication.desktop().screenGeometry()` 鍚堝苟锛?
### 8.2 鍦嗙幆鍏夋爣
- 鎸?搂5 鍧愭爣姣忓抚鏇存柊锛涚粯鍒跺悓蹇冨渾鐜紝鍗婂緞 20-40px 鍙皟
- **娑熸吉**锛氱紦瀛樼殑鑻ュ共鍘嗗彶鐜綅浠ユ寚鏁版墿鏁ｅ崐寰?+ 琛板噺 alpha 閲嶇粯锛屽舰鎴?鎺ㄥ姩鍦嗙幆甯︽稛婕粦鍔?鏁堟灉

### 8.3 娉ㄨ杞ㄨ抗鎷栧熬锛圙aze Trail锛夌畻娉?```
缁存姢鏃堕棿鎴崇偣浣嶉槦鍒?trail[]锛岄暱搴︽寜娑堟暎鏃堕棿 T 鎶樼畻
姣忓抚(60fps QTimer)锛?  trail.push((pos, t_now))
  娓呯悊 t_now - t > T 鐨勬棫鐐?  浠ユ椂闂翠负鐩镐綅娌胯矾寰勭粯鍒跺娈电嚎锛?    鐗囨閫忔槑搴? = base_alpha 脳 (1 - age/T)^2      # 闈炵嚎鎬ц“鍑?    鐗囨绾垮    = base_width 脳 (1 - age/T)        # 娓愮粏
    鐗囨棰滆壊    = 璧峰鑹?鈫?鏈鑹?鎻掑€?HSV 娓愬彉)
  闄勫姞锛氭部璺緞鐨勭Щ鍔?鍏夎剦鍐?锛堢浉浣?= t脳閫熷害锛夛紝钀ラ€犳祦鍔ㄨ川鎰?```
- **鍙傛暟鍖?*锛坄config/overlay.json`锛夛細`trail_color`锛堣捣濮?RGB锛夈€乣trail_width`銆乣decay_time`
  锛?.3-1.0s锛夈€乣ripple`锛堟稛婕紑鍏筹級銆乣pulse_speed`銆傝繍琛屾椂鐑洿鏂?- 娓叉煋绾跨▼涓庢帹鐞嗙嚎绋嬭В鑰︼細QTimer 鍙璇绘渶鏂板厜鏍囧潗鏍囩粯鍒讹紝涓嶉樆濉炴帹鐞?
### 8.4 闄勫姞璋冭瘯绐楀彛锛堝彲閫夛級
鐙珛 PyQt 绐楀彛鏄剧ず瑙ｇ爜瑙嗛 + 21 鐐归鏋?+ 鎵嬪娍鏍囩锛屼究浜庢爣瀹氫笌婕旂ず锛堝彲鍏抽棴锛夈€?
---

## 9. 鎵嬫満绔?UI 涓庣數鑴戠鍙犲姞灞傝璁?
### 9.1 鎵嬫満 App锛堟帹娴?+ 棰勮 + Overlay锛?
```
鈹屸攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?鈹?馃摴 棰勮鍖?SurfaceView+楠ㄩ)   鈹? 鈫?Overlay 瀹炴椂缁樺埗 21 鐐硅繛绾?鈹?     杩炴帴鐘舵€?鈼忕豢/鈼忕孩         鈹?鈹溾攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?鈹?鎺ㄦ祦鍙傛暟: 720p | 30fps | 8M   鈹?鈹?Overlay 鏄剧ず寮€鍏?[鉁匽          鈹?鈹?闀滃儚寮€鍏?       [鉁匽          鈹?鈹?[鈻?寮€濮嬫帹娴乚  [鈴?鍋滄]        鈹?鈹溾攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?鈹?鐘舵€? 寤惰繜 32ms | FPS 30      鈹? 鈫?鐢?PC 蹇冭烦鍥炰紶
鈹斺攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?```

- Camera2 鍙岃緭鍑猴紙`SurfaceTexture` 棰勮 + `MediaCodec input Surface` 缂栫爜锛夛紝闆堕澶栨嫹璐?- Overlay 鐢?`SkeletonOverlayView`锛堣嚜瀹氫箟 View锛宍onDraw` 鎸?PC 鍥炰紶鐨?21 鐐硅繛绾挎锛夊彔鍔犲湪棰勮涓?
### 9.2 PC 绔彔鍔犲眰
- 涓诲彔灞傦細鍦嗙幆 + 娉ㄨ杞ㄨ抗鎷栧熬锛埪?锛夛紝濮嬬粓缃《銆侀紶鏍囬€忎紶
- 璋冭瘯鍙犲眰锛堝彲閫夛級锛氭帹鐞嗚棰?+ 楠ㄦ灦 + 甯х巼/寤惰繜 HUD

### 9.3 鐘舵€佸悓姝?- PC 姣?1s 閫氳繃涓嬭閫氶亾鍥炰紶蹇冭烦 JSON锛歚{"type":"heartbeat","delay_ms":32,"fps":30}`锛屾墜鏈虹灞曠ず
- 鏂繛澶勭悊锛氭墜鏈虹鎸囨暟閫€閬块噸杩烇紙缁ф壙鏂囨。 搂8.3锛夛紱PC 绔秴鏃?3s 鍒ゅ畾绂荤嚎锛岃嚜鍔ㄩ殣钘忓彔灞?
---

## 10. 鍒嗛樁娈靛紑鍙戣鍒?
```mermaid
gantt
    title GestureMouse 寮€鍙戣鍒掞紙PC 绔帹鐞?+ ADB 鎺ㄦ祦鐗堬級
    dateFormat YYYY-MM-DD
    axisFormat %m-%d
    section 闃舵0 鏈€灏忛棴鐜獙璇?    璺戦€氭渶灏忛棴鐜?鎺ㄦ祦鈫掕В鐮佲啋鎺ㄧ悊鈫掔Щ鍔?鍦嗙幆) :2026-08-03, 1d
    ADB forward/reverse 杩為€氶獙璇?:2026-08-03, 2d
    MediaPipe PC 21鐐硅瘑鍒獙璇?:2026-08-03, 2d
    section 闃舵1 瑙嗛閾捐矾
    鎵嬫満 Camera2+MediaCodec 鎺ㄦ祦 :2026-08-05, 4d
    PC PyAV 瑙ｇ爜绠＄嚎 :2026-08-06, 4d
    闃舵1楠屾敹:甯х巼/寤惰繜杈炬爣 :milestone, 2026-08-10
    section 闃舵2 鎺ㄧ悊涓庢槧灏?    MediaPipe 鎺ュ叆+鍏抽敭鐐瑰洖浼?:2026-08-11, 4d
    鍧愭爣鏄犲皠+骞虫粦+姝诲尯+姣斾緥閫傞厤 :2026-08-12, 4d
    鎵嬫満 Overlay 楠ㄩ娓叉煋 :2026-08-13, 4d
    section 闃舵3 榧犳爣涓庣姸鎬佹満
    榧犳爣娉ㄥ叆(绉诲姩/鐐瑰嚮/鎷栨嫿/婊氬姩) :2026-08-17, 3d
    鎵嬪娍鐘舵€佹満+瀹归敊鏈哄埗 :2026-08-18, 4d
    鑷畾涔夋槧灏?JSON 閰嶇疆 :2026-08-20, 2d
    section 闃舵4 鎷栧熬娓叉煋
    鍦嗙幆+娑熸吉+娉ㄨ杞ㄨ抗鎷栧熬 :2026-08-24, 4d
    鎷栧熬鍙傛暟鍖栦笌璋冭瘯绐楀彛 :2026-08-26, 3d
    section 闃舵5 鑱旇皟涓庝氦浠?    绔埌绔仈璋?寤惰繜浼樺寲 :2026-08-28, 4d
    鎬ц兘/娓╁害/鏂繛浼樺寲 :2026-08-30, 3d
    閮ㄧ讲鏂囨。+浣跨敤鎵嬪唽+寮€婧愭暣鐞?:2026-09-01, 2d
```

**姣忛樁娈甸獙鏀舵爣鍑?*锛?- **闃舵0**锛氭渶灏忛棴鐜?1 澶╁唴璺戦€氾紙鎵嬫満鎺ㄦ祦 鈫?PC 瑙ｇ爜 鈫?MediaPipe 鈫?榧犳爣绉诲姩 + 鍦嗙幆娓叉煋锛夛紱
  ADB 鍙屽悜闅ч亾鏁版嵁寰€杩?<5ms锛汸C 绔憚鍍忓ご甯ц瘑鍒?21 鐐规垚鍔燂紱閫忔槑绐楀彛閫忎紶鐐瑰嚮姝ｅ父
- **闃舵1**锛氭墜鏈烘帹娴?30fps锛孭C 瑙ｇ爜绔埌绔棰戝欢杩?鈮?0ms锛岀敾闈㈡棤鑺卞睆
- **闃舵2**锛氬叧閿偣鍥炰紶鍚庢墜鏈?Overlay 瀹炴椂璺熸墜锛涘厜鏍囩Щ鍔ㄦ柟鍚戞纭紙鍚暅鍍忔牎姝ｏ級
- **闃舵3**锛? 绉嶆墜鍔挎槧灏勫叏閮ㄥ彲鐢紝璇Е鐜?<5%锛堣繛缁搷浣?100 娆＄粺璁★級
- **闃舵4**锛氭嫋灏炬祦鍔ㄣ€佹秷鏁ｃ€佸弬鏁拌皟鏁村疄鏃剁敓鏁堬紱鍦嗙幆骞虫粦璺熸墜鏃犺烦鍙?- **闃舵5**锛氱鍒扮寤惰繜 鈮?0ms锛?*鏂綉鐘舵€佷笅鍏ㄩ摼璺彲鐢?*锛涜繛缁繍琛?30 鍒嗛挓鎵嬫満娓╁害 鈮?5掳C锛?  鏂囨。涓庡紑婧愮墿鏂欓綈澶?
---

## 11. 鍏抽敭鎶€鏈闄╀笌楠岃瘉鏂规硶

### 11.1 椋庨櫓鐭╅樀

| 椋庨櫓椤?| 姒傜巼 | 褰卞搷 | 缂撹В鎺柦 |
|---|---|---|---|
| H.264 娴佽В鐮佽姳灞忥紙SPS/PPS/鍏抽敭甯т涪澶憋級 | 涓?| 楂?| 鏂祦鍚庨噸寤鸿繛鎺ワ紱缂栫爜绔瘡 1s 鎻?I 甯э紱瑙ｇ爜绔蹇嶄涪甯?|
| MediaCodec 鍚勬満鍨嬪欢杩?鍙傛暟宸紓 | 涓?| 涓?| 鍙傛暟闄嶇骇锛堥檷鍒嗚鲸鐜?鐮佺巼锛夛紱Baseline profile 鍏滃簳 |
| MediaPipe PC 鎺ㄧ悊寤惰繜瓒呴绠?| 涓?| 涓?| GPU delegate / 杈撳叆闄?480p锛涙祦姘寸嚎骞惰 |
| PyQt6 閫忔槑绐楀彛鎬ц兘/鍏煎 | 涓?| 涓?| 鍒嗗眰绐楀彛 + 灞€閮?update锛涗綆绔満闄嶅抚娓叉煋 |
| 鍓嶇疆鎽勫儚澶撮暅鍍?鏃嬭浆瀵艰嚧鏂瑰悜閿欎贡 | 楂?| 楂?| 鍥哄畾娴嬭瘯鐭╅樀锛堝父瑙佹満鍨嬮€愰」楠岃瘉锛夛紱鍙傛暟鍖栨棆鍚?|
| 鎵嬫満杩囩儹闄嶉 | 涓?| 涓?| 娓╂帶闄嶅抚/闄嶇爜鐜囷紱鎻愮ず鏁ｇ儹 |
| adb 澶氳澶?绔彛鍐茬獊 | 浣?| 涓?| 鎸囧畾 serial锛涚鍙ｅ彲閰?|
| 鍙嶄綔寮婃娴嬶紙LLMHF_INJECTED锛?| 浣?| 楂?| 椤圭洰瀹氫綅杈呭姪杈撳叆锛岀鐢ㄦ父鎴忓満鏅?|

### 11.2 楠岃瘉鏂规硶

| 鎸囨爣 | 鐩爣 | 鏂规硶 |
|---|---|---|
| 瑙嗛閾捐矾寤惰繜 | 鈮?0ms | 鎵嬫満绔敞鍏ユ绉掓椂闂存埑锛孭C 瑙ｇ爜绔樊鍊肩粺璁?|
| 绔埌绔欢杩?| 鈮?0ms | 鎵嬫満绔珮绮惧害鏃堕棿鎴?+ PC 渚ф祦姘寸嚎鎵撶偣姹囨€?|
| 绋冲畾甯х巼 | 鈮?0fps 杩炵画 30min | 鎵嬫満/PC 鍙岀 FPS 鏃ュ織 |
| 鍏夋爣绮惧害 | 缃戞牸鏍囧畾璇樊 <2% 灞忓 | 鎵撳嵃妫嬬洏鏍兼爣瀹氬浘锛岄€愭牸楠岃瘉鏄犲皠 |
| 鎵嬪娍璇Е鐜?| <5% | 100 娆″惊鐜搷浣滅粺璁?|
| 鎷栧熬瑙嗚 | 鑷劧娴佸姩銆佹棤鏂偣 | 涓昏楠屾敹 + 鎱㈠姩浣滃綍鍍忓鏍?|
| 娓╁害 | 鈮?5掳C@30min | 鎵嬫満娓╁害鐩戞帶 |
| 绾湰鍦伴獙璇?| 鏂綉鍙敤 | 鏂紑缃戠粶鍏ㄩ摼璺搷浣滈獙璇?|

---

## 12. 璁稿彲璇佷笌寮€婧愮瓥鐣?
### 12.1 渚濊禆璁稿彲姹囨€?
| 渚濊禆 | 鐗堟湰 | 鐢ㄩ€?| 璁稿彲 |
|---|---|---|---|
| MediaPipe Tasks Vision | 0.10.x | 鎵嬪娍璇嗗埆 | Apache 2.0 |
| PyAV锛團Fmpeg 缁戝畾锛?| 13.x | 瑙嗛瑙ｇ爜 | LGPL-2.1 |
| PyQt6 | 6.x | 鎷栧熬娓叉煋 | GPL-3.0 |
| pynput | 1.7+ | 榧犳爣鎺у埗 | LGPL-3.0 |
| Camera2 / MediaCodec / Kotlin | SDK | 鎺ㄦ祦涓?UI | Apache 2.0 |

> 璇存槑锛氭湰椤圭洰涓哄紑婧愰」鐩紝PyQt6 鐨?GPL-3.0 璁稿彲涓庨」鐩紑婧愭棤鍐茬獊锛涜嫢鏈潵甯屾湜渚濊禆鏇村鏉撅紝
> 鍙钩鏇夸负 API 鍏煎鐨?**PySide6锛圠GPL锛?*銆?
### 12.2 椤圭洰寮€婧愮瓥鐣?
- **椤圭洰璁稿彲璇?*锛氬缓璁?**MIT**锛堟垨 Apache 2.0锛夛紝涓庣幇鏈?GitHub 椤圭洰褰㈡垚宸紓鍖栵紝濉ˉ
  "鍒嗗竷寮忔墜鍔挎帶鍒?寮€婧愮敓鎬佺┖鐧?- **鎺ㄦ祦鍗忚鑷爺**锛氫粎鍊熼壌 scrcpy 鍗忚璁捐鎬濊矾锛屼笉寮曠敤鍏朵唬鐮侊紝閬垮厤 GPL 浼犳煋锛屼繚鎸?  椤圭洰璁稿彲璇佸共鍑€
- **寮€婧愪氦浠樼墿**锛堥樁娈?5 浜у嚭锛夛細
  - 浠撳簱缁撴瀯锛歚android-app/`銆乣pc/`銆乣config/`銆乣docs/`
  - `README.md`锛氬揩閫熼儴缃诧紙鐢佃剳绔?5 鍒嗛挓 + 鎵嬫満绔紪璇戞寚寮曪級
  - `requirements.txt`锛氫緷璧栨竻鍗?  - 浣跨敤鎵嬪唽 + 甯歌闂锛堢户鎵块檮褰?A 鎺掓煡娓呭崟锛?  - `LICENSE`

---

## 13. 鎶€鏈爤娓呭崟

| 绔?| 缁勪欢 | 鐗堟湰 | 璁稿彲 |
|---|---|---|---|
| Android | Kotlin / Camera2 / MediaCodec | minSdk 26, target 34 | Apache 2.0 |
| Android | Jetpack Compose / LocalServerSocket | 闅?Android Studio | Apache 2.0 |
| PC | Python | 3.8-3.12 | PSF |
| PC | mediapipe锛圱asks锛?| 0.10.x | Apache 2.0 |
| PC | PyAV | 13.x | LGPL-2.1 |
| PC | PyQt6 | 6.x | GPL-3.0 |
| PC | pynput | 1.7+ | LGPL-3.0 |

---

%% 鐗堟湰鍘嗗彶 %%
%%
 v1.0 - 鍒濆鐗堟湰锛氬熀浜庝袱浠借皟鐮旀枃妗?+ 閫夊瀷纭锛圥C 绔帹鐞?/ ADB 鎺ㄦ祦 / PyQt6 鎷栧熬娓叉煋锛夛紝
       瀹氫綅涓虹函鏈湴銆侀潪鍟嗕笟銆佸彲寮€婧愮殑鎶€鏈彲琛屾€ф帰绱紙POC demo锛?%%
