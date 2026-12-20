# SmartEditor ONE 조작 레시피 (ego-browser)

네이버 블로그 글쓰기 화면에서 검증한 코드 조각이다. 모두 `ego-browser nodejs` 한 라운드 안에서 쓴다. `task`, `page`는 SKILL.md 2단계에서 잡은 것이다.

> ✅ = 실제 에디터에서 동작을 확인함 · ⚠️ = 아직 확인하지 않음. 쓴 뒤 결과를 꼭 확인한다.

## 목차
1. 공통: 에디터 문서 잡기
2. 구성 요소 목록 ✅
3. 본문 전체 지우기 ✅
4. 붙여 넣기 ✅
5. 굵게 검사와 복구 ✅
6. 글자 크기 맞추기 ✅
7. 소제목으로 바꾸기 ✅
8. 인용구로 바꾸기 ⚠️
9. 제목 칸 채우기 ⚠️
10. 글자 비교 ✅
11. 막혔을 때

---

## 1. 공통: 에디터 문서 잡기

에디터는 `iframe#mainFrame` 안에 있다. `page.evaluate()` 안에서 매번 이렇게 잡는다.

```js
const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
```

드롭다운 버튼에는 고정 `loc`가 없어서 스냅샷에서 ref를 찾는다.

```js
const findButtonRef = (snap, label) => {
  const L = snap.split("\n");
  for (let i = 0; i < L.length; i++) {
    const m = L[i].match(/button \[ref=(\d+)\]/);
    if (m && L.slice(i + 1, i + 3).some(l => l.includes(label))) return "@" + m[1];
  }
  return null;
};
// 드롭다운을 연 뒤, listbox 안에서 옵션 ref 찾기
const findOptionRef = (snap, label) => {
  const L = snap.split("\n");
  const li = L.findIndex(l => l.trim() === "listbox");
  for (let i = li; i >= 0 && i < li + 40; i++) {
    const m = L[i]?.match(/button \[ref=(\d+)\]/);
    if (m && L[i + 1]?.includes(`"${label}"`)) return "@" + m[1];
  }
  return null;
};
```

툴바 버튼 이름: 문단 서식은 `"문단 서식 변경"`(옵션: 본문/소제목/인용구), 글자 크기는 `"글자 크기 변경"`(옵션: 11, 13, 15, 16, 19, 24, 28, 30, 34, 38).

## 2. 구성 요소 목록 ✅

```js
const comps = await page.evaluate(() => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  return [...doc.querySelectorAll(".se-component")].map(c =>
    c.className.split(" ")[1] + " : " + (c.innerText || "").slice(0, 30).replace(/\s+/g, " "));
});
console.log(comps.join("\n"));
```

- `se-documentTitle`: 제목 칸
- `se-text`: 본문 문단 묶음 (목록 포함)
- `se-sectionTitle`: 소제목
- `se-table`: 표
- 본문만 `se-text : 글감과 함께 나의 일상을 기록해보세요!` 하나라면 빈 본문이다 (안내 문구).

## 3. 본문 전체 지우기 ✅

사용자 확인을 받은 뒤에만 한다. 본문 안을 클릭하고 Cmd+A를 누르면 **본문만** 선택된다(제목은 남는다).

```js
const r = await page.evaluate(() => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  const ps = doc.querySelectorAll(".se-component:not(.se-documentTitle) .se-text-paragraph");
  const p = ps[ps.length - 1];
  p.scrollIntoView({ block: "center" });
  const fr = document.querySelector("iframe#mainFrame").getBoundingClientRect();
  const b = p.getBoundingClientRect();
  return { x: fr.left + b.left + 5, y: fr.top + b.top + b.height / 2 };
});
await page.mouse.click(r.x, r.y, { label: "click inside body" });
await page.keyboard.press("ControlOrMeta+a");
await page.keyboard.press("Delete");
// 2번 목록으로 제목만 남았는지 확인
```

안 되는 방법: `Shift+Cmd+End`나 Shift+클릭은 구성 요소를 넘어 선택하지 못했다. 한 글자만 지워졌다면 지운 글자를 되살린 뒤(`keyboard.insertText`) Cmd+A 방법을 쓴다.

## 4. 붙여 넣기 ✅

```js
const fs = await import("node:fs/promises");
const data = JSON.parse(await fs.readFile("/tmp/naver-md/payload.json", "utf8"));
let html = data.html;
// 제목 칸에 H1을 넣었다면 본문에서는 첫 줄을 뺀다
// if (titleFilled) html = html.replace(/^<p>.*?<\/p>/, "");

// 빈 본문 클릭
const r = await page.evaluate(() => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  const p = doc.querySelector(".se-component.se-text .se-text-paragraph");
  p.scrollIntoView({ block: "center" });
  const fr = document.querySelector("iframe#mainFrame").getBoundingClientRect();
  const b = p.getBoundingClientRect();
  return { x: fr.left + b.left + 5, y: fr.top + b.top + b.height / 2 };
});
await page.mouse.click(r.x, r.y, { label: "click empty body" });
await page.keyboard.paste({ text: data.text, html });
```

- 표(`<table>`)는 네이버 표로, `<ul>/<ol>`은 목록으로 들어간다.
- `<h1>~<h6>`은 소제목이 되지 않고 작은 글씨가 된다. 그래서 스크립트는 제목을 `<p>`로 내보내고 7번에서 바꾼다.

## 5. 굵게 검사와 복구 ✅

```js
const check = await page.evaluate((expected) => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  const got = [...doc.querySelectorAll(".se-component.se-text b, .se-component.se-sectionTitle b")]
    .map(b => b.innerText.trim()).filter(Boolean);
  const norm = a => a.join("").replace(/\s+/g, "");
  return { ok: norm(got) === norm(expected), got: got.length, expected: expected.length };
}, data.expected_bold);
console.log(check);
```

`ok:false`이고 `got`이 훨씬 많으면 커서 서식이 번진 것이다. 복구:

```js
await page.keyboard.press("ControlOrMeta+a");
await page.keyboard.press("ControlOrMeta+b");   // 굵게 해제. <b>가 남았으면 한 번 더
await page.keyboard.press("ControlOrMeta+a");
await page.keyboard.paste({ text: data.text, html }); // 선택 영역 위에 다시 붙여 넣기
// 다시 check
```

## 6. 글자 크기 맞추기 ✅

```js
const sizes = await page.evaluate(() => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  return [...new Set([...doc.querySelectorAll(".se-component.se-text span.__se-node")]
    .map(s => s.className.match(/se-fs\d+/)?.[0]))];
});
if (sizes.length !== 1 || sizes[0] !== "se-fs16") {
  await page.keyboard.press("ControlOrMeta+a");
  let snap = await page.snapshot();
  await page.click(findButtonRef(snap, "글자 크기 변경"));
  snap = await page.snapshot();
  await page.click(findOptionRef(snap, "16"));
}
```

## 7. 소제목으로 바꾸기 ✅

```js
for (const h of data.headings.map(x => x.text)) {
  const r = await page.evaluate((t) => {
    const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
    const p = [...doc.querySelectorAll(".se-component.se-text .se-text-paragraph")]
      .find(e => e.innerText.trim() === t.trim());
    if (!p) return null;
    p.scrollIntoView({ block: "center" });
    const fr = document.querySelector("iframe#mainFrame").getBoundingClientRect();
    const b = p.getBoundingClientRect();
    return { x: fr.left + b.left + 5, y: fr.top + b.top + b.height / 2 };
  }, h);
  if (!r) { console.log("not found:", h); continue; }
  await page.mouse.click(r.x, r.y, { label: "click heading line" });
  await page.keyboard.press("Home");
  await page.keyboard.press("Shift+End");
  let snap = await page.snapshot();
  await page.click(findButtonRef(snap, "문단 서식 변경"));
  snap = await page.snapshot();
  await page.click(findOptionRef(snap, "소제목"));

  // 소제목 서식: 크기 24 + 굵게 (사용자 지정) ⚠️ 이 부분은 아직 실제 에디터에서 확인 전
  const r2 = await page.evaluate((t) => {
    const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
    const p = [...doc.querySelectorAll(".se-component.se-sectionTitle .se-text-paragraph")]
      .find(e => e.innerText.trim() === t.trim());
    if (!p) return null;
    const fr = document.querySelector("iframe#mainFrame").getBoundingClientRect();
    const b = p.getBoundingClientRect();
    return { x: fr.left + b.left + 5, y: fr.top + b.top + b.height / 2 };
  }, h);
  await page.mouse.click(r2.x, r2.y, { label: "click section title" });
  await page.keyboard.press("Home");
  await page.keyboard.press("Shift+End");
  snap = await page.snapshot();
  await page.click(findButtonRef(snap, "글자 크기 변경"));
  snap = await page.snapshot();
  await page.click(findOptionRef(snap, "24"));
  const isBold = await page.evaluate((t) => {
    const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
    const p = [...doc.querySelectorAll(".se-component.se-sectionTitle .se-text-paragraph")]
      .find(e => e.innerText.trim() === t.trim());
    const b = p?.querySelector("b");
    return !!b && b.innerText.trim() === p.innerText.trim();
  }, h);
  if (!isBold) {
    await page.keyboard.press("Home");
    await page.keyboard.press("Shift+End");
    await page.keyboard.press("ControlOrMeta+b");
  }
}
// 2번 목록에서 se-sectionTitle 개수가 headings 개수와 같은지 확인하고,
// 각 소제목의 span에 se-fs24가 있고 <b>로 감싸였는지 확인한다.
// 굵게가 CSS로만 들어가 <b>가 없다면 isBold 판단을 스크린샷으로 대신한다.
```

같은 텍스트의 문단이 본문에 둘 이상이면 `find`가 첫 번째만 잡는다. 그럴 때는 순서를 세어 n번째를 잡는다.

## 8. 인용구로 바꾸기 ⚠️

7번과 같은 방식으로, 옵션 이름만 `"인용구"`로 바꾼다. 여러 줄 인용은 첫 줄을 클릭하고 `Home` 후 `Shift+ArrowDown`을 (줄 수 − 1)번, `Shift+End`로 넓혀서 선택한다. 결과는 2번 목록으로 확인한다(`se-quotation` 같은 구성 요소가 생기는지). 잘 안 되면 일반 문단으로 두고 보고한다.

## 9. 제목 칸 채우기 ⚠️

```js
const t = await page.evaluate(() => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  const p = doc.querySelector(".se-documentTitle .se-text-paragraph");
  const fr = document.querySelector("iframe#mainFrame").getBoundingClientRect();
  const b = p.getBoundingClientRect();
  return { text: p.innerText.trim(), x: fr.left + b.left + 5, y: fr.top + b.top + b.height / 2 };
});
// t.text가 비었거나 안내 문구("제목")일 때만 채운다
await page.mouse.click(t.x, t.y, { label: "click title field" });
await page.keyboard.insertText(data.title_candidate);
```

스크린샷으로 제목이 들어갔는지, 안내 문구가 겹쳐 남지 않았는지 확인한다.

## 10. 글자 비교 ✅

```js
const cmp = await page.evaluate((expected) => {
  const doc = document.querySelector("iframe#mainFrame")?.contentDocument || document;
  const got = [...doc.querySelectorAll(".se-component:not(.se-documentTitle)")]
    .map(c => c.innerText).join("");
  const n = s => s.replace(/[\s\u00a0\u200b]+/g, "");
  const a = n(got), b = n(expected);
  if (a === b) return { ok: true };
  let i = 0; while (i < a.length && a[i] === b[i]) i++;
  return { ok: false, at: i, editor: a.slice(Math.max(0, i - 20), i + 20), source: b.slice(Math.max(0, i - 20), i + 20) };
}, data.expected_text);
console.log(cmp);
```

제목 칸에 H1을 넣었다면 `expected_text`의 앞부분에서 그 제목 텍스트를 빼고 비교한다.

## 11. 막혔을 때

| 증상 | 원인과 대처 |
|---|---|
| 본문 전체가 굵게 | 커서에 굵게 서식이 남아 있었다. 5번 복구 |
| 글자 크기가 19 등으로 커짐 | 붙여 넣기가 이전 서식을 이어받았다. 6번 |
| 제목이 작은 글씨 | `<h>` 태그는 소제목이 되지 않는다. 7번 |
| 한 글자만 지워짐 | 구성 요소를 넘는 선택이 안 됐다. 3번의 Cmd+A |
| 드롭다운 ref를 못 찾음 | 문단이 선택되지 않은 상태. 문단을 다시 클릭하고 스냅샷을 새로 찍는다 |
| 로그인 화면 | `task.handOff()` 후 사용자에게 로그인 부탁 |
| 도움말 패널이 본문을 가림 | `page.click('loc=role:button[name="닫기"]')` |
