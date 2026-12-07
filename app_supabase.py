# ABA 3 - FISIOTERAPIA
    # =========================
    with aba_fisio:
        st.subheader(
            "Relatório de Fisioterapia"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Atendimentos",
            qtd_fisio
        )

        col2.metric(
            "Bruto",
            f"R$ {bruto_fisio:.2f}"
        )

        col3.metric(
            "Taxas",
            f"R$ {taxas_fisio:.2f}"
        )

        col4.metric(
            "Líquido",
            f"R$ {liquido_fisio:.2f}"
        )

        st.divider()
        st.subheader(
            "Atendimentos do período"
        )

        cursor.execute("""
            SELECT
                paciente,
                data,
                valor,
                valor_liquido,
                forma_pagamento,
                profissional
            FROM fisioterapia
            WHERE data BETWEEN ? AND ?
            ORDER BY data DESC
        """, (
            data_inicio,
            data_fim
        ))

        fisio_mes = cursor.fetchall()

        if len(fisio_mes) == 0:
            st.info(
                "Nenhum atendimento nesse período."
            )

        else:
            for atendimento in fisio_mes:
                st.write(
                    f"**{atendimento[0]}** | "
                    f"{atendimento[1]} | "
                    f"R$ {atendimento[2]:.2f} | "
                    f"Líquido: R$ {(atendimento[3] or 0):.2f} | "
                    f"{atendimento[4]} | "
                    f"{atendimento[5]}"
                )

    # =========================
    # ABA 4 - DESPESAS
    # =========================
    with aba_despesas:
        st.subheader(
            "Relatório de Despesas"
        )

        col1, col2 = st.columns(2)

        col1.metric(
            "Quantidade de despesas",
            qtd_despesas
        )

        col2.metric(
            "Total de despesas",
            f"R$ {total_despesas:.2f}"
        )

        st.divider()
        st.subheader(
            "Despesas do período"
        )

        cursor.execute("""
            SELECT
                descricao,
                categoria,
                valor,
                data,
                forma_pagamento
            FROM despesas
            WHERE data BETWEEN ? AND ?
            ORDER BY data DESC
        """, (
            data_inicio,
            data_fim
        ))

        despesas_mes = cursor.fetchall()

        if len(despesas_mes) == 0:
            st.info(
                "Nenhuma despesa nesse período."
            )

        else:
            for despesa in despesas_mes:
                st.write(
                    f"**{despesa[0]}** | "
                    f"{despesa[1]} | "
                    f"R$ {despesa[2]:.2f} | "
                    f"{despesa[3]} | "
                    f"{despesa[4]}"
                )