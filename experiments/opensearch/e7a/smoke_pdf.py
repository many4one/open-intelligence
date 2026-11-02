"""Synthetic long PDF for attachment cutoff detection; never a corpus document."""
from pathlib import Path

def make_pdf(path):
    objects=[None,b'<< /Type /Catalog /Pages 2 0 R >>',b'',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    pages=[]
    for page in range(30):
        lines=[f'E7A synthetic cutoff diagnostic {page:02d}-{line:02d} '+('abcd efgh ijkl mnop '*3) for line in range(50)]
        if page==29:lines[-1]='E7A_COMPLETE_AFTER_100000'
        commands='BT /F1 8 Tf 40 750 Td 12 TL\n'+'\n'.join('('+line+') Tj T*' for line in lines)+'\nET'
        stream=commands.encode();pid=len(objects);pages.append(pid)
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {pid+1} 0 R >>'.encode())
        objects.append(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
    objects[2]=f'<< /Type /Pages /Count {len(pages)} /Kids [ '.encode()+b' '.join(f'{i} 0 R'.encode() for i in pages)+b' ] >>'
    raw=b'%PDF-1.4\n';offsets=[0]
    for i,obj in enumerate(objects[1:],1):offsets.append(len(raw));raw+=f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n'
    start=len(raw);raw+=f'xref\n0 {len(objects)}\n0000000000 65535 f \n'.encode()
    raw+=b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets[1:])
    raw+=f'trailer\n<< /Size {len(objects)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
    Path(path).write_bytes(raw)

if __name__=='__main__':
    import sys
    make_pdf(sys.argv[1])
