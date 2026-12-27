"""One final observation bundle and one agent report, still under the control deadline.

Trusted host only. Do not give a worker access to tickets, callbacks or timers.
A declaration receipt does not certify any physical outcome.
"""
from __future__ import annotations

from secrets import token_hex
from time import monotonic_ns

if __package__:
    from .vla_diag_rua_deadline import CommandWindow, require
else:
    from vla_diag_rua_deadline import CommandWindow, require


class DeclarationWindow(CommandWindow):
    """Commit to the terminal view profile and camera set before the first control tick."""
    def __init__(self,instruction,initial,step,*,budget,wall_ns,frames,cameras,profile,clock=monotonic_ns):
        require(type(cameras) in (tuple,list) and cameras and all(type(c) is str and c for c in cameras) and
                len(set(cameras))==len(cameras) and type(profile) is str and profile and frames is not None,
                'explicit terminal profile and camera list required')
        self._views = tuple(cameras)
        self._profile = profile
        self._token = None
        self._report = None
        super().__init__(instruction,initial,step,budget=budget,wall_ns=wall_ns,frames=frames,clock=clock)

    def read_final(self,camera,*,frame,profile):
        raise ValueError('use the complete one-shot terminal bundle')

    def _expired(self):
        try:
            return super()._expired()
        except BaseException:
            if self._report is not None and self._report['status'] in ('reading','waiting'):
                self._report['status'] = 'clock_error'
            raise

    def _end_report(self,status,choice=None):
        r = self._report
        # The entire reply interval includes formatting, IPC and any idle time.
        reply = self._last-self._ready if r['status']=='waiting' else 0
        elapsed = self._last-self._started
        other = elapsed-r['control_ns']-r['sensor_ns']-reply
        require(other>=0,'overlapping phase clocks')
        r.update(status=status,choice=choice,elapsed_ns=elapsed,reply_interval_ns=reply,
                 other_terminal_ns=other,wall_reached=self._last>=self._cut)

    def begin_declaration(self,*,frame):
        """Return a host token and all permitted frames, or (token, None) at expiry."""
        with self._exclusive():
            require(self._terminal and self._closed and self._host.owner=='closed' and self._token is None and
                    type(frame) is int and frame==self.tick,'not a new confirmed terminal frame')
            self._terminal = False
            self._token = token_hex(16)
            self._report = dict(status='reading',choice=None,frame=frame,delivered=0,sensor_ns=0,
                                control_ns=self._physical_end-self._started)
            images = {}
            for camera in self._views:
                if self._expired():
                    self._end_report('sensor_expired')
                    return self._token,None
                start = self._last
                try:
                    images[camera] = self._host.read(camera,frame=frame,profile=self._profile)
                except BaseException:
                    self._report['status'] = 'sensor_error'
                    raise
                late = self._expired()
                self._report['sensor_ns'] += self._last-start
                if late:
                    self._end_report('sensor_expired')
                    return self._token,None
            self._ready = self._last
            self._report.update(status='waiting',delivered=len(images))
            return self._token,images

    def finish_declaration(self,token,choice):
        """Validate the external reply first. Pass None after a missing reply; do not retry."""
        with self._exclusive():
            require(type(token) is str and token==self._token and self._report['status']=='waiting',
                    'unknown or spent declaration ticket')
            late = self._expired()
            if choice is None:
                self._end_report('not_received')
            elif late:
                self._end_report('reply_expired')
            elif type(choice) is not str or choice not in ('DONE','FAILED'):
                self._end_report('invalid')
            else:
                self._end_report('received',choice)
            return self._report.copy()

    def declaration_status(self,token):
        """Read-only lookup, not permission to send another request."""
        with self._exclusive():
            if type(token) is not str or token!=self._token:
                return dict(status='unknown',choice=None)
            return self._report.copy()


def measured_floor(*,control_ns,post_ns,waits_ns,reference_ns):
    """Two disjoint measured segments with an unknown gap. Not a deadline verdict."""
    require(type(waits_ns) in (tuple,list) and len(waits_ns)==4 and
            all(type(v) is int and v>0 for v in (*waits_ns,control_ns,post_ns,reference_ns)),
            'expected four non-overlapping waits and positive nanoseconds')
    first = sum(waits_ns[:3])
    last = waits_ns[-1]
    require(control_ns>=first and post_ns>=last,'overlap or inconsistent segment clocks')
    floor = control_ns+post_ns
    return dict(control_ns=control_ns,post_ns=post_ns,measured_ns=floor,control_wait_ns=first,
                final_wait_ns=last,wait_ns=first+last,other_measured_ns=floor-first-last,
                control_below=control_ns<reference_ns,measured_at_least=floor>=reference_ns,
                crossing=control_ns<reference_ns<=floor,wait_at_least=first+last>=reference_ns)
