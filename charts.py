def make_jominy_screening(result):
    dist_mm = np.linspace(1.5, 50.0, 60)
    c = result["inputs"].carbon
    comp = result["composition"]
    alloy_factor = (
        1.0
        + 0.45 * comp.get("Mn", 0.0)
        + 0.55 * comp.get("Cr", 0.0)
        + 0.85 * comp.get("Mo", 0.0)
        + 0.25 * comp.get("Ni", 0.0)
    )
    max_hrc = min(68.0, 20.0 + 60.0 * np.sqrt(max(c, 0.05)))
    min_hrc = max(15.0, 14.0 + 18.0 * c)
    decay = 12.0 * alloy_factor
    hrc = min_hrc + (max_hrc - min_hrc) * np.exp(-((dist_mm - 1.5) / decay) ** 1.35)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dist_mm,
            y=hrc,
            mode="lines+markers",
            name="Screening Jominy profile",
            line=dict(color="#E85D2A", width=3),
            marker=dict(size=5),
            hovertemplate="Distance=%{x:.1f} mm<br>Hardness=%{y:.1f} HRC<extra></extra>",
        )
    )
    fig.add_annotation(
        text="SCHEMATIC / EDUCATIONAL — SCREENING HARDENABILITY ESTIMATE",
        xref="paper",
        yref="paper",
        x=0.5,
        y=1.08,
        showarrow=False,
        font=dict(size=11, color="#E85D2A"),
    )
    fig.update_xaxes(title="Distance from quenched end (mm)", gridcolor="#E5E8E5", color="#68747A")
    fig.update_yaxes(title="Estimated Hardness (HRC)", range=[10, 70], gridcolor="#E5E8E5", color="#68747A")
    fig.update_layout(**_base_layout(390))
    return fig
