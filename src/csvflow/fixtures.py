"""Deterministic multiline CSV samples."""


HEADER = b"row_id,revision,account,amount,note\r\n"
ROW1 = b'R1,1,A100,10.50,"\xe6\x99\xae\xe9\x80\x9a"\r\n'
ROW2_BAD = b'R2,1,A200,nope,"\xe5\xbe\x85\xe6\xa0\xb8"\r\n'
ROW2_GOOD = b'R2,1,A200,20.00,"\xe5\xbe\x85\xe6\xa0\xb8"\r\n'
ROW3 = b'R3,1,A300,7.25,"\xe7\xac\xac\xe4\xb8\x80\xe8\xa1\x8c\n\xe7\xac\xac\xe4\xba\x8c\xe8\xa1\x8c ""\xe5\xbc\x95\xe5\x8f\xb7"""\r\n'


def sample_stream(bad=True):
    data = HEADER + ROW1 + (ROW2_BAD if bad else ROW2_GOOD) + ROW3
    return data


def generated_stream(count):
    data = bytearray(HEADER)
    for index in range(max(0, count)):
        data.extend(f"R{index},1,A{100+index:03d},10.50,note-{index}\r\n".encode())
    return bytes(data)
