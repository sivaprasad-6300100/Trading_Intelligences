from django.http import JsonResponse

from .dhan import DhanError, call


def broker(request):
    result = {"connected": False, "message": "", "holdings": [], "cash": None}
    try:
        profile = call("profile")
        result.update(connected=True, dataPlan=profile.get("dataPlan"),
                      validity=profile.get("tokenValidity"))
    except DhanError as error:
        result["message"] = str(error)
        return JsonResponse(result)
    try:
        funds = call("fundlimit")
        result["cash"] = funds.get("availabelBalance", funds.get("availableBalance"))
    except DhanError as error:
        result["message"] = f"Funds: {error}"
    try:
        result["holdings"] = [{"symbol": h.get("tradingSymbol"), "quantity": h.get("totalQty"),
                               "average": h.get("avgCostPrice")} for h in call("holdings")]
    except DhanError as error:
        if "DH-1111" not in str(error):  # DH-1111: no holdings
            result["message"] = f"Holdings: {error}"
    return JsonResponse(result)
