"""Perform local, non-sending mailbox checks. Never print address values."""
import os
import re


class MailboxError(ValueError):
    """Only static diagnostics and allowlisted field names are safe for logs."""


FIELDS = ('GMAIL_ADDRESS', 'APPLE_MI_TEST_RECIPIENT', 'APPLE_MI_RECIPIENT')


def address(value):
    value = value.strip()
    if not value:
        raise MailboxError('주소가 비어 있습니다.')
    if value.count('@') > 1:
        raise MailboxError('주소는 한 개만 입력하세요. 여러 주소는 지원하지 않습니다.')
    if any(token in value for token in (',', ';', '<', '>', '"', "'", ':', '[', ']')):
        raise MailboxError('이름, 구분 기호, 링크, 따옴표 없이 이메일 주소만 입력하세요.')
    if not value.isascii() or any(c.isspace() for c in value):
        raise MailboxError('주소 내부의 공백, 줄바꿈 또는 지원하지 않는 문자를 확인하세요.')
    if not re.fullmatch(r'[a-zA-Z0-9_.+%-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,}',value):
        raise MailboxError('아이디와 @, 도메인이 포함된 이메일 주소 한 개를 입력하세요.')
    return value


def validate(fields):
    errors = []
    result = {}
    for key in FIELDS:
        if key not in fields:
            continue
        try:
            result[key] = address(fields[key])
        except MailboxError as exc:
            errors.append(f'{key} 설정 오류. {exc}')
    if errors:
        raise MailboxError(' '.join(errors))
    return result


if __name__ == '__main__':
    try:
        validate({name: os.environ.get(name, '') for name in FIELDS})
    except MailboxError as error:
        print(f'::error title=Apple MI 주소 검사::{error}')
        raise SystemExit(1)
    print('Apple MI 주소 형식 확인 완료. 로그인 및 메일 발송 없음.')
