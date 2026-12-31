"""Trusted Hybrid adapter: inspect once *after* hand-back, never overwrite the past.

A visual worker only receives `prompt` and three front RGB frames. It has no
clock, fault flag, simulator, command source, actuation trace or score access.
"""
if __package__:
    from . import vla_diag_rua_post_return as path
else:
    import vla_diag_rua_post_return as path

VERSION = 'hybrid-visual-recovery-v1'
need = path.need


def times(slot):
    need(type(slot) is int and slot in (0,1),'unknown hand-back')
    t = path.RETURNS[slot]
    return (t-path.LENGTH,t,t+path.LENGTH)


def prompt(instruction,order,slot,flip):
    times(slot)
    need(type(flip) is bool and order in ('near','far') and type(instruction) is str,'unknown tool')
    options = ['{"feedback":true} = switch to feedback to make up missed movement',
               '{"feedback":false} = keep playing the existing movement']
    menu = '\n'.join(options[::-1] if flip else options)
    phase = ('first','second')[slot]
    return (f'User: {instruction}.\nThe selected tool moves the {order} object first. We are now sliding the '
            f'{phase} object in that sequence. These front-camera images are one second apart: before the '
            'handoff, at the handoff, and now. The hand should keep moving during both intervals. Compare '
            'movement from image 1 to 2 with movement from image 2 to 3. If the hand stalled after the '
            'handoff, switch to feedback. If the hand kept moving, continue the existing movement. Do not '
            'change which object is moved first.\n'+menu+
            '\nCall one tool by returning its JSON object only, without explanation or Markdown.')


def photos(hashes,slot):
    need(len(hashes)==len(path.PHOTOS)*len(path.VIEWS),'missing cameras')
    return [hashes[path.PHOTOS.index(t)*len(path.VIEWS)] for t in times(slot)]


def execute(instruction,initial,reference,servo,apply,capture,slot,fault,order,flip,decide):
    """The decision callback accepts (text, RGB8 byte tuple), returns exactly a bool.

    Advance the trusted feedback source in shadow so it uses the actual current
    TCP when selected. The recorded proposals use the original path until the
    last image is available, including during any outage. No additional draws.
    """
    import numpy as np
    points = times(slot)
    path.check_fault(fault)
    need(fault is None or fault==points[1],'wrong intervention window')
    need(type(reference) is bytes and len(reference)==28*path.task.TICKS,'bad action tape')
    tape = np.frombuffer(reference,dtype='<f4').reshape(path.task.TICKS,7)
    text = prompt(instruction,order,slot,flip)
    visible = []
    count = 0
    feedback = None

    def advance(u):
        nonlocal count
        result = apply(u)
        count += 1
        return result

    def camera(name):
        image = capture(name)
        if name == path.VIEWS[0] and count in points:
            need(count==points[len(visible)],'duplicate or stale view')
            visible.append(image.tobytes())
        return image

    def actions():
        nonlocal feedback
        for t,u in enumerate(tape):
            need(t==count,'actuator drift')
            if t==points[-1]:
                need(len(visible)==3 and feedback is None,'incomplete visual prefix')
                feedback = decide(text,tuple(visible))
                need(type(feedback) is bool,'invalid tool reply')
            current = next(servo)
            yield current if feedback else u.copy()

    sent,written,meta = path.execute(instruction,initial,actions(),advance,camera,fault)
    need(feedback is not None and count==path.task.TICKS and
         list(map(path.sha,visible))==photos(meta['photos'],slot),'image/decision drift')
    return sent,written,meta,feedback
