import os

def create_raw_pdf(output_path: str):
    """Generates a valid, parseable PDF file containing standard commercial subcontract text."""
    pages_content = [
        """COMMERCIAL SOLAR EPC SUBCONTRACT AGREEMENT
PROJECT: High-Desert 15MWdc Utility-Scale Solar PV Installation
GENERAL CONTRACTOR: Apex Commercial Constructors LLC
SUBCONTRACTOR: SunShield Energy Systems Inc.
DATE OF AGREEMENT: November 20, 2026

ARTICLE 1: SCOPE OF SUBCONTRACT WORK
1.1 Subcontractor shall furnish all labor, supervision, specialized tools, and tooling necessary for the turnkey mechanical installation of 24,000 Tier-1 bifacial photovoltaic (PV) modules, single-axis tracker torque-tube assembly, and 1500V DC underground feeder collection systems in strict conformity with Project Specifications Rev 4.
1.2 The Contract Price is $1,850,000.00 fixed lump sum, subject only to authorized written Change Orders executed prior to work execution.

ARTICLE 8: PAYMENT TERMS, RETAINAGE, AND PAY-WHEN-PAID TRAPS
8.1 Monthly Progress Payments: Contractor shall pay Subcontractor monthly billings within forty-five (45) days after Contractor receives payment from Owner.
8.2 Retainage: Contractor shall withhold ten percent (10%) retainage from each progress draw. Said retainage shall be held until final acceptance of the entire 15MW facility by Owner and final release of all Owner liens.
8.3 Pay-When-Paid Condition Precedent: Receipt of payment by Contractor from Owner shall be an express condition precedent to Contractor's obligation to disburse any progress or retainage payment to Subcontractor. Subcontractor explicitly assumes the financial credit risk of Owner non-payment or insolvency.""",

        """ARTICLE 14: SCHEDULE, DELAYS, AND LIQUIDATED DAMAGES EXPOSURE
14.1 Time is of the strict essence for all Intermediate Milestones and Substantial Completion.
14.2 Mechanical Completion Date: September 30, 2026. Substantial Completion Date: October 31, 2026.
14.3 Liquidated Damages: If Subcontractor fails to achieve Mechanical Completion or Substantial Completion on or before the Scheduled Completion Dates, Subcontractor shall pay to Contractor liquidated damages in the amount of $5,000.00 per calendar day for each and every calendar day of delay.
14.4 Uncapped Exposure: Liquidated damages shall accrue daily without notice and SHALL NOT BE SUBJECT TO ANY MAXIMUM FINANCIAL CAP, PERCENTAGE CEILING, OR LIMITATION OF LIABILITY.
14.5 Weather and Site Delays: Rain delays, extreme wind days preventing module flying, or ground saturation shall not constitute excusable delays unless formally approved in writing forty-eight (48) hours in advance by Owner's Independent Engineer.

ARTICLE 17: BROAD-FORM INDEMNIFICATION AND CONSEQUENTIAL DAMAGES
17.1 Indemnification: To the maximum extent permitted by law, Subcontractor shall defend, indemnify, and hold harmless Contractor, Project Owner, and Financing Lenders from and against all liabilities, claims, lawsuits, and defense costs arising out of the Work, regardless of whether caused in whole or in part by the negligence, strict liability, or fault of Contractor.
17.2 Consequential Damages Asymmetry: Subcontractor waives all claims for lost profits, overhead absorption, and consequential damages against Contractor. However, Contractor reserves all rights to pass through Owner lost power purchase agreement (PPA) revenues and utility tariff penalties against Subcontractor.""",

        """ARTICLE 22: GEOTECHNICAL AND DIFFERING SITE CONDITIONS
22.1 Site Investigation: Subcontractor represents it has thoroughly examined the 120-acre project parcel. Subcontractor disclaims all rights to claim additional compensation or schedule extensions arising from subsurface rock, boulders, hardpan refusal, or buried debris.
22.2 Refusal and Pre-Drilling: In the event driven steel H-piles encounter subsurface refusal prior to 10-foot embedment, Subcontractor shall provide hydraulic rock drilling rigs and steel casings at its sole expense without any adjustment to the Subcontract Sum.

ARTICLE 26: UTILITY INTERCONNECTION AND WITNESS TESTING
26.1 Subcontractor shall coordinate with Regional Transmission Operator (RTO) and Local Electric Utility during 34.5kV substation witness testing and anti-islanding verification.
26.2 Subcontractor warrants all equipment and labor for two (2) years following Utility Energization Permission to Operate (PTO), irrespective of whether OEM equipment manufacturer warranties have expired."""
    ]

    # Create minimalist standard PDF 1.4 syntax
    objects = []
    
    # Obj 1: Catalog
    # Obj 2: Pages
    # Obj 3..N: Page objects & Content streams
    page_obj_ids = []
    content_obj_ids = []
    
    obj_index = 3
    for _ in pages_content:
        page_obj_ids.append(obj_index)
        content_obj_ids.append(obj_index + 1)
        obj_index += 2
        
    font_obj_id = obj_index
    obj_index += 1

    pdf_parts = []
    pdf_parts.append("%PDF-1.4\n")
    
    offsets = {}
    
    def add_obj(num, content):
        offsets[num] = sum(len(p.encode('latin1')) for p in pdf_parts)
        pdf_parts.append(f"{num} 0 obj\n{content}\nendobj\n")

    # Catalog
    add_obj(1, f"<< /Type /Catalog /Pages 2 0 R >>")
    
    # Pages
    kids_str = " ".join([f"{pid} 0 R" for pid in page_obj_ids])
    add_obj(2, f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>")
    
    # Font
    add_obj(font_obj_id, f"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    
    # Add pages
    for i, p_text in enumerate(pages_content):
        pid = page_obj_ids[i]
        cid = content_obj_ids[i]
        
        # Escape parenthesis and format lines
        lines = p_text.split('\n')
        stream_commands = ["BT", f"/F1 10 Tf", "50 750 Td", "14 TL"]
        for line in lines:
            sanitized = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            stream_commands.append(f"({sanitized}) '")
        stream_commands.append("ET")
        stream_str = "\n".join(stream_commands)
        
        add_obj(pid, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {cid} 0 R /Resources << /Font << /F1 {font_obj_id} 0 R >> >> >>")
        add_obj(cid, f"<< /Length {len(stream_str.encode('latin1'))} >>\nstream\n{stream_str}\nendstream")

    # Xref & Trailer
    xref_offset = sum(len(p.encode('latin1')) for p in pdf_parts)
    total_objs = obj_index
    pdf_parts.append(f"xref\n0 {total_objs}\n0000000000 65535 f \n")
    for o in range(1, total_objs):
        off = offsets.get(o, 0)
        pdf_parts.append(f"{off:010d} 00000 n \n")
        
    pdf_parts.append(f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n")

    full_pdf = "".join(pdf_parts)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(full_pdf.encode('latin1'))
    print(f"Generated PDF at {output_path} ({len(full_pdf)} bytes)")

if __name__ == "__main__":
    create_raw_pdf("public/sample_subcontract.pdf")
    create_raw_pdf("api/sample_contract.pdf")
