# naver-blog-markdown

마크다운으로 쓴 글을 **ego-browser**로 네이버 블로그 에디터(SmartEditor ONE)에 옮겨, 포스팅하기 좋은 네이버 서식으로 바꿔 주는 Claude Code 스킬입니다.

글의 내용은 바꾸지 않습니다. 서식만 바꿉니다.

## 하는 일

- 마크다운 제목 → 네이버 소제목 (크기 24, 굵게)
- 굵게, 기울임, 취소선, 링크 → 그대로
- 글머리 기호·번호 목록, 표, 인용 → 네이버 목록, 표, 인용구
- 붙여 넣은 뒤 에디터의 글자를 원본과 한 글자씩 비교해서 빠지거나 바뀐 글자가 없는지 확인

## 하지 않는 일

- 문장 수정, 맞춤법 교정, 내용 재구성
- 발행 (발행 버튼은 직접 누르세요)
- 이미지 업로드 (넣을 위치를 알려 줍니다)

## 필요한 것

- [Claude Code](https://claude.com/claude-code)
- ego-browser (ego lite) 와 그 Claude Code 스킬, 네이버에 로그인된 상태
- Python 3

## 설치

```bash
git clone https://github.com/sjlee42/naver-blog-markdown.git ~/.claude/skills/naver-blog-markdown
```

## 사용

1. ego 브라우저에서 네이버 블로그 글쓰기 화면을 엽니다.
2. Claude Code에서 요청합니다.

```
이 md 파일 네이버 블로그에 넣어줘: ~/notes/my-post.md
```

## 구성

```
SKILL.md                     작업 순서와 원칙
scripts/md2naver.py          마크다운 → 붙여 넣기용 HTML 변환 (텍스트는 그대로)
references/editor-recipes.md 에디터 조작 코드와 문제 해결
```
