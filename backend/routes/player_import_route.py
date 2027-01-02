from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query
from pydantic import BaseModel

from services import club_import_service as svc
from services import player_import_service as pisvc

router = APIRouter(prefix="/player-import", tags=["player-import"])


@router.get("/search")
async def search_players(q: str = Query(..., min_length=2)):
    return {"results": pisvc.search_players_by_name(q)}


@router.get("/custom-teams")
async def custom_teams():
    return {"teams": await pisvc.list_custom_teams()}


@router.post("/preview")
async def preview(
    file: UploadFile = File(...),
    destination_external_id: str | None = Form(None),
    destination_team_id: str | None = Form(None),
):
    content = await file.read()
    try:
        csv_rows = pisvc.parse_csv(content)
    except Exception:
        raise HTTPException(400, "Nao foi possivel ler o CSV enviado.")
    if not csv_rows:
        raise HTTPException(400, "O CSV nao tem nenhuma linha valida (precisa de ao menos a coluna de nome).")

    if destination_team_id:
        try:
            return await pisvc.build_review_custom_team(csv_rows, destination_team_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc))

    if not svc.available():
        raise HTTPException(404, "Base de clubes nao encontrada no servidor.")
    return pisvc.build_review(csv_rows, destination_external_id)


class ApplyRow(BaseModel):
    row_index: int
    name: str
    age: int
    nationality: str
    position: str
    computed_overall: int
    estimated_market_value: int
    estimated_monthly_wage: int | None = None
    attributes: dict
    candidates: list[dict]
    action: str
    chosen_player_id: str | None = None


class ApplyRequest(BaseModel):
    destination_external_id: str | None = None
    destination_team_id: str | None = None
    rows: list[ApplyRow]


@router.post("/warnings")
async def warnings(req: ApplyRequest):
    decisions = [r.dict() for r in req.rows]
    if req.destination_team_id:
        return {"warnings": await pisvc.compute_warnings_custom_team(decisions, req.destination_team_id)}
    return {"warnings": pisvc.compute_warnings(decisions, req.destination_external_id)}


@router.post("/apply")
async def apply(req: ApplyRequest):
    decisions = [r.dict() for r in req.rows]
    try:
        if req.destination_team_id:
            return await pisvc.apply_to_custom_team(decisions, req.destination_team_id)
        result = pisvc.apply_import(decisions, req.destination_external_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return result


# ── Jogadores duplicados ──────────────────────────────────────────────────

@router.get("/duplicates")
async def duplicates():
    return {"pairs": pisvc.list_possible_duplicates()}


class DismissDuplicateRequest(BaseModel):
    player_id_a: str
    player_id_b: str


@router.post("/duplicates/dismiss")
async def dismiss_duplicate(req: DismissDuplicateRequest):
    pisvc.dismiss_duplicate(req.player_id_a, req.player_id_b)
    return {"ok": True}


class DeleteDuplicateRequest(BaseModel):
    player_id: str


@router.post("/duplicates/delete")
async def delete_duplicate(req: DeleteDuplicateRequest):
    return pisvc.delete_player_from_baseline(req.player_id)
