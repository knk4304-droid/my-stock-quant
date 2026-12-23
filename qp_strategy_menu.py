"""Stable strategy IDs; period guidance is heuristic, not measured performance."""
from investor_flow_ui import FLOW_MODES
LABELS={
'종합점수순':'전 기간',
'현재매수유망순':'진입조건 우선·기간 참고',
'추세·위험균형순':'연구·성과 미검증',
'반등유망순':'패턴 관찰·성과 미검증',
'눌림목매수유망순':'패턴 관찰·성과 미검증',
'추세돌파유망순':'패턴 관찰·성과 미검증',
'최근 5일 수익률순':'단기 참고',
'최근 20일 수익률순':'스윙·중기 참고',
'낮은 변동성순':'중기·장기 참고', **dict.fromkeys(FLOW_MODES,'수급 관찰·검증 전')}
def ordered_modes(period):
    priority=next((v for k,v in {
        '단기':['현재매수유망순','추세돌파유망순','눌림목매수유망순'],
        '스윙':['추세·위험균형순','눌림목매수유망순','반등유망순'],
        '중기':['추세·위험균형순','반등유망순'],
        '장기':['추세·위험균형순','낮은 변동성순']}.items() if str(period).startswith(k)),[])
    return list(dict.fromkeys(['종합점수순',*priority,*LABELS]))
def mode_label(mode):
    return f'{mode} ({LABELS[mode]})'
