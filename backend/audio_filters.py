"""Shared finishing filters for films and timeline exports."""

FINITE_AUDIO = r'aeval=if(isnan(val(ch))+isinf(val(ch))\,0\,val(ch)):c=same'


def normalize(lufs=-16, peak=-1.5, range_=11):
    # Some FFmpeg loudnorm graphs emit NaN for silent inputs. Sanitize before
    # limiting/encoding, where non-finite samples can become full-scale noise.
    # Establish the final channel layout before aeval. Deferred mono-to-stereo
    # negotiation with the AAC encoder crashes the bundled FFmpeg build.
    return f'aformat=channel_layouts=stereo,loudnorm=I={lufs}:TP={peak}:LRA={range_},' + FINITE_AUDIO
