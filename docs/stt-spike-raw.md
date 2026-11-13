# Prisma STT findings for Tamil / Tanglish

Test audio: synthetic 4-turn claims call (26.24 s), Timbre timbre-v3.0 voices Kalpana (agent) and Prakash (customer), 16 kHz.

## Reference script

- **agent** @ 0.0s: Vanakkam, Star Health claims desk. Ungal claim number sollunga.
- **customer** @ 5.48s: Claim number CL 4 5 2 1. Cashless approval innum varala, hospital la wait panrom.
- **agent** @ 13.76s: Purinjuthu. Discharge summary upload pannitingala? Adhu illama approval varaadhu.
- **customer** @ 20.84s: Nethu upload panniten. Romba late aagudhu, please seekiram pannunga.

## Results

| Strategy | OK | Seconds | Error |
| --- | --- | --- | --- |
| batch v3 stereo multi_channel ta-IN | yes | 20.8 |  |
| batch v3 mono diarization speakers=2 ta-IN | yes | 18.4 |  |
| batch v3 mono codemix ta-IN,en-IN | yes | 7.8 |  |
| batch v2.5 stereo multi_channel ta-IN | yes | 27.6 |  |
| rest v3 ta-IN (1 turn) | yes | 3.3 |  |
| rest v3 ta-IN codemix (1 turn) | yes | 2.3 |  |
| rest v3 transliterate (1 turn) | yes | 2.1 |  |
| rest v3 indic-auto (1 turn) | yes | 2.8 |  |
| rest v2.5 ta-IN (1 turn) | yes | 2.4 |  |
| stream v3 ta-IN (mono call) | yes | 40.5 |  |

## Outputs

### batch v3 stereo multi_channel ta-IN

```json
[
  {
    "start": 0.0,
    "end": 5.09,
    "speaker": 1,
    "language": "ta-IN",
    "text": "வணக்கம் ஸ்டார் ஹெல்த் கிளைம்ஸ் டெஸ்க் உங்கள் கிளைம் நம்பர் சொல்லுங்க."
  },
  {
    "start": 5.09,
    "end": 9.344,
    "speaker": 2,
    "language": "ta-IN",
    "text": "கிளெய்ம் நம்பர் சி எல் நான்கு ஐந்து இரண்டு ஒன்று."
  },
  {
    "start": 9.344,
    "end": 13.76,
    "speaker": 2,
    "language": "ta-IN",
    "text": "கேஷ்லெஸ் அப்ரூவல் இன்னும் வரால, ஹாஸ்பிட்டல்ல வெயிட் பண்றோம்."
  },
  {
    "start": 13.76,
    "end": 20.5,
    "speaker": 1,
    "language": "ta-IN",
    "text": "புரிஞ்சத்து டிஸ்சார்ஜ் சம்மரி அப்லோட் பண்ணிட்டீங்களா, அதுவும் இல்லமா அப்ரூவல் வராதது."
  },
  {
    "start": 20.5,
    "end": 26.24,
    "speaker": 2,
    "language": "ta-IN",
    "text": "நிறுத்து, அப்லோட் பண்ணிவிட்டேன். ரொம்ப லேட் ஆகுது, ப்ளீஸ் சீக்கிரம் பண்ணுங்க."
  }
]
```

### batch v3 mono diarization speakers=2 ta-IN

```json
[
  {
    "start": 0.0,
    "end": 5.09,
    "speaker": 1,
    "language": "ta-IN",
    "text": "வணக்கம் ஸ்டார் ஹெல்த் கிளைம்ஸ் டெஸ்க் உங்கள் கிளைம் நம்பர் சொல்லுங்க."
  },
  {
    "start": 5.09,
    "end": 9.344,
    "speaker": 2,
    "language": "ta-IN",
    "text": "கிளெய்ம் நம்பர் சி எல் நான்கு ஐந்து இரண்டு ஒன்று."
  },
  {
    "start": 9.344,
    "end": 13.76,
    "speaker": 2,
    "language": "ta-IN",
    "text": "கேஷ்லெஸ் அப்ரூவல் இன்னும் வரால, ஹாஸ்பிட்டல்ல வெயிட் பண்றோம்."
  },
  {
    "start": 13.76,
    "end": 20.51,
    "speaker": 1,
    "language": "ta-IN",
    "text": "புறிஞ்சத்து டிஸ்சார்ஜ் சம்மரி அப்லோட் பண்ணிட்டீங்களா, அதுவும் இல்லமா அப்ரூவல் வராதது."
  },
  {
    "start": 20.51,
    "end": 26.24,
    "speaker": 2,
    "language": "ta-IN",
    "text": "நிறுத்து, அப்லோட் பண்ணித் தரும். ரொம்ப லேட் ஆகுது, ப்ளீஸ் சீக்கிரம் பண்ணுங்க."
  }
]
```

### batch v3 mono codemix ta-IN,en-IN

```json
[
  {
    "start": 0.0,
    "end": 5.09,
    "speaker": 1,
    "language": "ta-IN",
    "text": "வணக்கம் Star Health claims desk உங்கள் claim number சொல்லுங்க."
  },
  {
    "start": 5.09,
    "end": 9.344,
    "speaker": 2,
    "language": "ta-IN",
    "text": "கிளெய்ம் நம்பர் CL-4521."
  },
  {
    "start": 9.344,
    "end": 13.76,
    "speaker": 2,
    "language": "ta-IN",
    "text": "Cashless approval இன்னும் வரால, hospital-ல wait பண்ணுறோம்."
  },
  {
    "start": 13.76,
    "end": 20.51,
    "speaker": 1,
    "language": "ta-IN",
    "text": "புறிஞ்சத்து discharge summary upload பண்ணிட்டீங்களா, அதுவும் இல்லமா approval வராதது."
  },
  {
    "start": 20.51,
    "end": 26.24,
    "speaker": 2,
    "language": "ta-IN",
    "text": "நிறுத்து upload பண்ணித் தரும். ரொம்ப late ஆகுது please சீக்கிரம் பண்ணுங்க."
  }
]
```

### batch v2.5 stereo multi_channel ta-IN

```json
[
  {
    "start": 0.0,
    "end": 5.09,
    "speaker": 1,
    "language": null,
    "text": "வணக்கம் ஸ்டார் ஹெல்த் கிளைம்ஸ் டெஸ்க் உங்கள் கிளைம் நம்பர் சொல்லுங்க"
  },
  {
    "start": 5.09,
    "end": 9.344,
    "speaker": 2,
    "language": null,
    "text": "கிளைம் நம்பர் சிஎல் நான்கு ஐந்து இரண்டு ஒன்று"
  },
  {
    "start": 9.344,
    "end": 13.76,
    "speaker": 2,
    "language": null,
    "text": "கேஷ்லெஸ் அப்ரூவல் இன்யூம் வராலா ஹாஸ்பிட்டலில் வெயிட் பேண்ட்ரோம்"
  },
  {
    "start": 13.76,
    "end": 20.5,
    "speaker": 1,
    "language": null,
    "text": "புரிஞ்சுத்தூ டிஸ்சார்ஜ் சம்மரி அப்லோட் பண்ணிட்டிங்களா அதுவும் இல்லாமல் அப்ரூவல் வராதோ"
  },
  {
    "start": 20.5,
    "end": 26.24,
    "speaker": 2,
    "language": null,
    "text": "நேத்து அப்லோட் பண்ணி தென் ரோம்பா லேட் ஆகுதூ ப்ளீஸ் சீக்கிராம் பண்ணுங்க"
  }
]
```

### rest v3 ta-IN (1 turn)

```json
{
  "success": true,
  "request_id": "req_d9d940c2f3ad",
  "transcript": "கிளெய்ம் நம்பர் சி எல் நான்கு ஐந்து இரண்டு ஒன்று கேஷ்லெஸ் அப்ரூவல் இன்னும் வரால ஹாஸ்பிட்டல்ல வெயிட் பண்றோம்.",
  "model": "prisma-v3.0",
  "processing_time": 0.2896993160247803,
  "end_to_end_latency": 0.2914741039276123,
  "detected_language_code": "ta-IN"
}
```

### rest v3 ta-IN codemix (1 turn)

```json
{
  "success": true,
  "request_id": "req_59ea68542665",
  "transcript": "க்ளேம் நம்பர் CL-4521 கேஷ்லெஸ் அப்ரூவல் இன்னும் வரால ஹாஸ்பிட்டல்ல வெயிட் பண்றோம்.",
  "model": "prisma-v3.0",
  "processing_time": 0.26360154151916504,
  "end_to_end_latency": 0.2654447555541992,
  "detected_language_code": "ta-IN"
}
```

### rest v3 transliterate (1 turn)

```json
{
  "success": true,
  "request_id": "req_00b7f31853b5",
  "transcript": "Claim number CL-naangu aindhu irandu ondru cashless approval innum varala hospital la wait panrom.",
  "model": "prisma-v3.0",
  "processing_time": 0.21577239036560059,
  "end_to_end_latency": 0.21725773811340332
}
```

### rest v3 indic-auto (1 turn)

```json
{
  "success": true,
  "request_id": "req_752a183f5b6c",
  "transcript": "கிளெய்ம் நம்பர் சி எல் நான்கு ஐந்து இரண்டு ஒன்று கேஷ்லெஸ் அப்ரூவல் இன்னும் வரால ஹாஸ்பிட்டல்ல வெயிட் பண்றோம்.",
  "model": "prisma-v3.0",
  "processing_time": 0.2778291702270508,
  "end_to_end_latency": 0.2794921398162842,
  "detected_language_code": "ta-IN"
}
```

### rest v2.5 ta-IN (1 turn)

```json
{
  "success": true,
  "request_id": "req_6bcccbcf288b",
  "transcript": "க்ளைம் நம்பர் சிஎல் நான்கு ஐந்து இரண்டு ஒன்று கேஷ்லெஸ் அப்ரூவல் இன்னும் வராலா ஹாஸ்பிட்டலில் வெயிட் பண்ணுறோம்",
  "model": "prisma-v2.5",
  "processing_time": 0.4149355888366699,
  "end_to_end_latency": 0.41676974296569824
}
```

### stream v3 ta-IN (mono call)

```json
[
  {
    "text": "வணக்கம் ஸ்டார் ஹெல்த் கிளைம்ஸ் டெஸ்க்.",
    "dur_ms": 3104.0,
    "idx": 1
  },
  {
    "text": "உங்கள் கிளைம் நம்பர் சொல்லுங்க",
    "dur_ms": 2208.0,
    "idx": 2
  },
  {
    "text": "கிளெய்ம் நம்பர் சி எல் நான்கு ஐந்து இரண்டு ஒன்று.",
    "dur_ms": 3744.0,
    "idx": 3
  },
  {
    "text": "கேஷ்லெஸ் அப்ரூவல் இன்னும் வரால, ஹாஸ்பிட்டல்ல வெயிட் பண்றோம்.",
    "dur_ms": 4416.0,
    "idx": 4
  },
  {
    "text": "புரிஞ்சது",
    "dur_ms": 1664.0,
    "idx": 5
  },
  {
    "text": "டிஸ்சார்ஜ் சம்மரி அப்லோட் பண்ணிட்டிங்களா",
    "dur_ms": 2816.0,
    "idx": 6
  },
  {
    "text": "அதுவும் இல்லாமல் அப்ரூவல் வராது.",
    "dur_ms": 2752.0,
    "idx": 7
  },
  {
    "text": "நிறுத்து, அப்லோட் பண்ணிவிட்டேன்.",
    "dur_ms": 1952.0,
    "idx": 8
  },
  {
    "text": "ரொம்ப லேட் ஆகுது ப்ளீஸ் சீக்கிரம் பண்ணுங்க",
    "dur_ms": 3328.0,
    "idx": 9
  }
]
```
