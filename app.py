"""ExpertAttend.sys - Continuous Wizard Expert System."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from flask_session import Session  # type: ignore[reportMissingImports]


@dataclass(frozen=True)
class Question:
    id: int
    key: str
    category: str
    title: str
    detail: str


QUESTIONS = [
    Question(1, "org_voting", "Organizational Urgency", "Agenda ini melibatkan voting atau keputusan formal?", "Termasuk pengesahan kebijakan, pemilihan, atau persetujuan strategis."),
    Question(2, "org_pic_utama", "Organizational Urgency", "Anda adalah PIC utama agenda ini?", "Peran yang sulit digantikan karena memegang konteks dan keputusan utama."),
    Question(3, "org_delegasi_tersedia", "Organizational Urgency", "Ada delegasi yang benar-benar siap mewakili Anda?", "Delegasi dianggap siap bila memahami konteks dan berwenang mengambil keputusan operasional."),
    Question(4, "org_stakeholder_luar", "Organizational Urgency", "Agenda ini melibatkan stakeholder eksternal penting?", "Misalnya mitra, dosen pembina, sponsor, atau pihak institusi lain."),
    Question(5, "org_ada_sanksi", "Organizational Urgency", "Ada risiko sanksi bila Anda tidak hadir?", "Sanksi dapat berupa teguran resmi, pengurangan nilai kinerja, atau dampak administratif."),
    Question(6, "org_finalisasi_agenda", "Organizational Urgency", "Pertemuan ini tahap finalisasi keputusan?", "Keputusan pada tahap ini biasanya sulit diubah setelah rapat selesai."),
    Question(7, "acad_bentrok_kuliah", "Academic Urgency", "Waktu agenda bentrok dengan kuliah atau praktikum wajib?", "Agenda akademik wajib yang berpengaruh ke nilai atau presensi."),
    Question(8, "acad_deadline_ketat", "Academic Urgency", "Ada deadline tugas akademik mendesak hari ini?", "Deadline yang jika terlewat bisa berdampak signifikan pada nilai."),
    Question(9, "acad_pekan_ujian", "Academic Urgency", "Saat ini sedang pekan UTS/UAS?", "Periode ujian biasanya membutuhkan prioritas fokus dan waktu tambahan."),
    Question(10, "tech_harus_luring", "Technical & Internal", "Kehadiran harus dilakukan secara luring/offline?", "Agenda tidak menyediakan opsi partisipasi daring yang setara."),
    Question(11, "tech_lokasi_jauh", "Technical & Internal", "Lokasi agenda cukup jauh dari posisi Anda saat ini?", "Perjalanan membutuhkan biaya atau waktu tempuh besar."),
    Question(12, "tech_info_kritis", "Technical & Internal", "Anda memegang informasi teknis penting yang belum dibagikan?", "Informasi ini dibutuhkan tim agar agenda berjalan benar."),
    Question(13, "tech_durasi_panjang", "Technical & Internal", "Durasi agenda diperkirakan lebih dari 3 jam?", "Durasi panjang berpotensi mengganggu tanggung jawab lain."),
    Question(14, "tech_dependency_langsung", "Technical & Internal", "Keputusan agenda bergantung langsung pada input Anda?", "Tanpa input Anda, progres agenda dapat tertunda atau salah arah."),
    Question(15, "personal_sedang_sakit", "Personal & Social", "Kondisi fisik Anda sedang tidak fit atau sakit?", "Termasuk gejala yang dapat memburuk jika dipaksakan hadir penuh."),
    Question(16, "personal_burnout_berat", "Personal & Social", "Anda sedang mengalami burnout berat?", "Kondisi mental yang menurunkan kapasitas fokus dan kualitas keputusan."),
    Question(17, "personal_riwayat_absen_tinggi", "Personal & Social", "Riwayat ketidakhadiran Anda pada agenda serupa sudah tinggi?", "Ketidakhadiran tambahan dapat memengaruhi kepercayaan tim."),
    Question(18, "personal_darurat_keluarga", "Personal & Social", "Ada keperluan darurat pribadi atau keluarga saat ini?", "Situasi darurat yang perlu ditangani segera."),
    Question(19, "social_peluang_networking", "Personal & Social", "Agenda ini memberi peluang networking strategis untuk Anda?", "Kesempatan membangun relasi penting untuk tim atau karier."),
    Question(20, "social_akses_dokumentasi_memadai", "Personal & Social", "Dokumentasi agenda tersedia lengkap untuk akses asinkron?", "Notulen, rekaman, atau ringkasan keputusan dapat diakses dengan baik."),
]

TOTAL_QUESTIONS = len(QUESTIONS)
QUESTION_BY_ID = {question.id: question for question in QUESTIONS}

app = Flask(__name__, template_folder="templates")
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "expert-attend-secret")
app.config["SESSION_TYPE"] = os.getenv("SESSION_TYPE", "filesystem")
app.config["SESSION_USE_SIGNER"] = True
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_FILE_DIR"] = os.getenv(
    "SESSION_FILE_DIR", os.path.join(os.getcwd(), ".flask_session")
)
os.makedirs(app.config["SESSION_FILE_DIR"], exist_ok=True)
Session(app)


def _load_working_memory() -> dict[str, bool]:
    raw = session.get("working_memory")
    if not isinstance(raw, dict):
        return {}

    normalized = {}
    for question in QUESTIONS:
        if question.key in raw:
            normalized[question.key] = bool(raw[question.key])
    return normalized


def _save_working_memory(working_memory: dict[str, bool]) -> None:
    session["working_memory"] = working_memory
    session.modified = True


def _first_unanswered_question(working_memory: dict[str, bool]) -> int | None:
    for question in QUESTIONS:
        if question.key not in working_memory:
            return question.id
    return None


def _answered_facts(working_memory: dict[str, bool]) -> list[dict[str, str | bool]]:
    facts = []
    for question in QUESTIONS:
        if question.key in working_memory:
            facts.append(
                {
                    "title": question.title,
                    "value": working_memory[question.key],
                    "category": question.category,
                }
            )
    return facts


def _true_input_facts(working_memory: dict[str, bool]) -> list[dict[str, str]]:
    true_facts = []
    for question in QUESTIONS:
        if working_memory.get(question.key):
            true_facts.append(
                {
                    "fact": question.key,
                    "label": question.title,
                    "category": question.category,
                }
            )
    return true_facts


def run_expert_system(working_memory: dict[str, bool]) -> dict:
    facts: dict[str, bool] = {key: bool(value) for key, value in working_memory.items()}
    chain = []

    rules: list[tuple[str, str, Callable[[dict[str, bool]], bool], str]] = [
        (
            "R1",
            "Konflik akademik aktif karena bentrok kuliah/praktikum, deadline ketat, atau pekan ujian.",
            lambda f: f.get("acad_bentrok_kuliah") or f.get("acad_deadline_ketat") or f.get("acad_pekan_ujian"),
            "izin_akademik",
        ),
        (
            "R2",
            "Kondisi kesehatan mengharuskan prioritas pemulihan.",
            lambda f: f.get("personal_sedang_sakit"),
            "izin_sakit",
        ),
        (
            "R3",
            "Ada kondisi darurat pribadi/keluarga yang harus diprioritaskan.",
            lambda f: f.get("personal_darurat_keluarga"),
            "izin_darurat",
        ),
        (
            "R4",
            "PIC utama atau voting tanpa delegasi mewajibkan kehadiran penuh.",
            lambda f: f.get("org_pic_utama") or (f.get("org_voting") and not f.get("org_delegasi_tersedia")),
            "prioritas_hadir_penuh",
        ),
        (
            "R5",
            "Stakeholder luar hadir dan tidak ada konflik akademik, sehingga kehadiran langsung bernilai tinggi.",
            lambda f: f.get("org_stakeholder_luar") and not f.get("izin_akademik"),
            "prioritas_hadir_penuh",
        ),
        (
            "R6",
            "Finalisasi dengan dependency langsung tanpa delegasi memperkuat kebutuhan hadir.",
            lambda f: f.get("org_finalisasi_agenda") and f.get("tech_dependency_langsung") and not f.get("org_delegasi_tersedia"),
            "prioritas_hadir_penuh",
        ),
        (
            "R7",
            "Sanksi atau riwayat absen tinggi menuntut komitmen kehadiran.",
            lambda f: f.get("org_ada_sanksi") or f.get("personal_riwayat_absen_tinggi"),
            "reputasi_harus_dijaga",
        ),
        (
            "R8",
            "Delegasi menjadi opsi karena ada wakil dan agenda bisa dibagi.",
            lambda f: f.get("org_delegasi_tersedia") and (f.get("org_voting") or f.get("org_finalisasi_agenda") or f.get("tech_durasi_panjang")),
            "opsi_delegasi",
        ),
        (
            "R9",
            "Hambatan jarak, durasi panjang, atau burnout mengarah ke kehadiran sebagian.",
            lambda f: f.get("tech_lokasi_jauh") or f.get("tech_durasi_panjang") or f.get("personal_burnout_berat"),
            "opsi_hadir_sebagian",
        ),
        (
            "R10",
            "Informasi teknis kritis yang belum terdokumentasi mendorong kehadiran langsung.",
            lambda f: f.get("tech_info_kritis") and not f.get("social_akses_dokumentasi_memadai"),
            "prioritas_hadir_penuh",
        ),
        (
            "R11",
            "Akses dokumentasi memadai memberi ruang untuk delegasi terkontrol.",
            lambda f: f.get("social_akses_dokumentasi_memadai") and not f.get("prioritas_hadir_penuh"),
            "opsi_delegasi",
        ),
        (
            "R12",
            "Peluang networking strategis memperkuat manfaat kehadiran.",
            lambda f: f.get("social_peluang_networking"),
            "nilai_hadir_bertambah",
        ),
    ]

    for cycle in range(1, 8):
        fired_any = False
        for rule_id, description, predicate, asserted_fact in rules:
            if not facts.get(asserted_fact, False) and predicate(facts):
                facts[asserted_fact] = True
                chain.append(
                    {
                        "cycle": cycle,
                        "rule": rule_id,
                        "description": description,
                        "asserted": asserted_fact,
                    }
                )
                fired_any = True
        if not fired_any:
            break

    if facts.get("izin_darurat"):
        recommendation = "Izin Darurat"
        explanation = (
            "Sistem mendeteksi kondisi darurat pribadi/keluarga. "
            "Prioritas utama adalah penanganan situasi darurat dengan komunikasi resmi ke tim."
        )
        reason_points = [
            "Fakta darurat aktif sehingga keputusan izin didahulukan.",
            "Dokumentasikan alasan darurat dan tunjuk PIC pengganti sementara jika memungkinkan.",
        ]
        palette = {"ring": "#fb7185", "badge": "#881337", "text": "#fecdd3"}
    elif facts.get("izin_akademik") or facts.get("izin_sakit"):
        recommendation = "Izin Resmi (Akademik/Sakit)"
        explanation = (
            "Kebutuhan akademik atau kesehatan sedang prioritas. "
            "Ambil izin resmi agar tanggung jawab akademik/fisik tetap terjaga tanpa konflik berlebihan."
        )
        reason_points = [
            "Aturan prioritas izin akademik/sakit terpicu pada working memory.",
            "Lakukan koordinasi materi rapat melalui notulen atau briefing pasca agenda.",
        ]
        palette = {"ring": "#22d3ee", "badge": "#164e63", "text": "#cffafe"}
    elif facts.get("prioritas_hadir_penuh") or facts.get("reputasi_harus_dijaga"):
        recommendation = "Wajib Hadir Penuh"
        explanation = (
            "Faktor organisasi bernilai kritis: peran inti, voting tanpa delegasi, stakeholder luar, "
            "atau risiko reputasi/sanksi. Kehadiran penuh paling aman untuk menjaga hasil agenda."
        )
        reason_points = [
            "Aturan kewajiban hadir aktif berdasarkan urgensi organisasi.",
            "Disarankan hadir dari awal sampai akhir untuk menjaga kualitas keputusan.",
        ]
        palette = {"ring": "#34d399", "badge": "#064e3b", "text": "#d1fae5"}
    else:
        recommendation = "Hadir Sebagian/Delegasi"
        explanation = (
            "Kondisi memungkinkan fleksibilitas: delegasi tersedia, hambatan teknis/pribadi terkelola, "
            "dan tidak ada indikator kewajiban hadir penuh."
        )
        reason_points = [
            "Gunakan mode hadir pada bagian penting lalu delegasikan sisanya.",
            "Pastikan transfer konteks dan keputusan dicatat rapi untuk tindak lanjut.",
        ]
        palette = {"ring": "#67e8f9", "badge": "#0e7490", "text": "#ecfeff"}

    return {
        "recommendation": recommendation,
        "explanation": explanation,
        "reason_points": reason_points,
        "palette": palette,
        "working_memory": facts,
        "chain": chain,
    }


@app.route("/")
def root() -> str:
    return redirect(url_for("pakar_landing"))


@app.route("/pakar", methods=["GET", "POST"])
def pakar_landing() -> str:
    working_memory = _load_working_memory()

    if request.method == "POST":
        action = request.form.get("action", "start")

        if action == "continue" and working_memory:
            next_question = _first_unanswered_question(working_memory)
            if next_question is None:
                return redirect(url_for("pakar_result"))
            return redirect(url_for("pakar_quiz", q_id=next_question))

        session.pop("working_memory", None)
        _save_working_memory({})
        return redirect(url_for("pakar_quiz", q_id=1))

    answered_count = len(working_memory)
    progress_percent = int((answered_count / TOTAL_QUESTIONS) * 100)
    return render_template(
        "pakar.html",
        total_questions=TOTAL_QUESTIONS,
        answered_count=answered_count,
        progress_percent=progress_percent,
    )


@app.route("/pakar/quiz/<int:q_id>", methods=["GET", "POST"])
def pakar_quiz(q_id: int) -> str:
    if q_id < 1 or q_id > TOTAL_QUESTIONS:
        return redirect(url_for("pakar_landing"))

    working_memory = _load_working_memory()
    first_unanswered = _first_unanswered_question(working_memory)

    if first_unanswered is not None and q_id > first_unanswered:
        return redirect(url_for("pakar_quiz", q_id=first_unanswered))

    question = QUESTION_BY_ID[q_id]
    current_answer = working_memory.get(question.key)

    if request.method == "POST":
        answer = request.form.get("answer")
        if answer in {"true", "false"}:
            working_memory[question.key] = answer == "true"
            _save_working_memory(working_memory)

            next_question = q_id + 1
            if next_question > TOTAL_QUESTIONS:
                return redirect(url_for("pakar_result"))
            return redirect(url_for("pakar_quiz", q_id=next_question))

    answered_count = len(working_memory)
    progress_percent = int((answered_count / TOTAL_QUESTIONS) * 100)

    return render_template(
        "pakar_quiz.html",
        question=question,
        total_questions=TOTAL_QUESTIONS,
        progress_percent=progress_percent,
        answered_count=answered_count,
        answered_facts=_answered_facts(working_memory),
        current_answer=current_answer,
    )


@app.route("/pakar/result")
def pakar_result() -> str:
    working_memory = _load_working_memory()
    first_unanswered = _first_unanswered_question(working_memory)

    if first_unanswered is not None:
        return redirect(url_for("pakar_quiz", q_id=first_unanswered))

    result = run_expert_system(working_memory)
    return render_template(
        "pakar_result.html",
        result=result,
        total_questions=TOTAL_QUESTIONS,
        true_input_facts=_true_input_facts(working_memory),
    )


@app.route("/api/expert", methods=["POST"])
def api_expert() -> tuple:
    data = request.get_json(silent=True) or {}
    working_memory = {question.key: bool(data.get(question.key, False)) for question in QUESTIONS}
    return jsonify(run_expert_system(working_memory)), 200


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    base_port = int(os.getenv("FLASK_PORT", os.getenv("PORT", "5050")))

    for port in [base_port + i for i in range(0, 10)] + [8000, 8080]:
        try:
            print(f"Mencoba menjalankan server di http://{host}:{port}")
            app.run(debug=True, host=host, port=port, use_reloader=False)
            break
        except OSError as exc:
            winerror = getattr(exc, "winerror", None)
            if winerror in (10013, 10048):
                print(f"Port {port} tidak tersedia ({winerror}). Mencoba port berikutnya...")
                continue
            raise
