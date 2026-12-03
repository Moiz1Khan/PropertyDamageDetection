from app.services import deal_engine


def test_profit_uses_asking_not_capped_by_mao():
    arv = 400_000
    rehab = 50_000
    ask = 350_000
    mao = deal_engine.compute_max_offer(arv, rehab)
    assert ask > mao
    profit = deal_engine.compute_profit(arv, ask, rehab)
    assert profit < 0