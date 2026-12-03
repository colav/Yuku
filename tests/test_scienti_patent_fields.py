import unittest

from yuku.scienti_entities import (
    empty_kahi_patent,
    merge_entity_documents,
    normalize_occurrence,
    route_cvlac,
    route_gruplac,
)
from yuku.scienti_patent_fields import (
    applicant_entries,
    fields_from_occurrences,
    filing_date,
    institution_name,
    is_ip_office,
    jurisdiction_code,
    parties,
)


class PatentPartiesTest(unittest.TestCase):
    def test_patent_offices_are_recognized_without_false_positives(self):
        for value in (
            "Superintendencia De Industria Y Comercio - S.I.C",
            "Instituto Nacional da Propriedade Industrial (INPI)",
            "United States Patent and Trademark Offic",
            "World Intellectual Proprty Organization",
            "Oficina Española de Patentes y Marcas OEPM",
            "INTERNATIONAL APPLICATION PUBLISHED UNDER THE PATENT COOPERATION TREATY",
        ):
            self.assertTrue(is_ip_office(value), value)
        for value in (
            "OLIMPIA MANAGEMENT S.A",
            "Project Management Office S.A",
            "ECOFLORA AGRO S.A.S [CO/CO]; Mall Indiana Center, Oficina 279",
            "Universidad Industrial de Santander",
        ):
            self.assertFalse(is_ip_office(value), value)

    def test_co_holders_split_only_when_every_part_is_an_organization(self):
        self.assertEqual(
            parties("Ecopetrol S.A. y Universidad Pontificia Bolivariana"),
            [("Ecopetrol S.A", ""), ("Universidad Pontificia Bolivariana", "")],
        )
        for value in (
            "Universidad Militar Nueva Granada, UMNG",
            "Universidad Pedagógica Y Tecnológica De Colombia - Uptc - Sede Tunja",
            "Corporación para el Desarrollo de la Biotecnología - Corporación Biotec",
        ):
            self.assertEqual(parties(value), [(value, "")])

    def test_a_person_must_be_an_author_of_the_record(self):
        authors = ["Carlos Lizardo Corzo Ruiz"]
        self.assertEqual(
            parties("CARLOS LIZARDO CORZO RUIZ Y UNIVERSIDAD SANTO TOMÁS", authors),
            [("CARLOS LIZARDO CORZO RUIZ", "person"), ("UNIVERSIDAD SANTO TOMÁS", "")],
        )
        self.assertEqual(parties("Bouygues Telecom", authors), [("Bouygues Telecom", "")])

    def test_applicants_drop_offices_placeholders_labels_and_shares(self):
        record = {
            "applicant": "Promigas S.A. E.S.P. (70%) y Fundación Universidad del Norte (30%)",
            "holder": "patente",
        }
        self.assertEqual(
            [entry["name"] for entry in applicant_entries(record, "cvlac")],
            ["Promigas S.A. E.S.P", "Fundación Universidad del Norte"],
        )
        self.assertEqual(
            applicant_entries({"holder": "Superintendencia de Industria y Comercio"}, "gruplac"),
            [],
        )
        self.assertEqual(
            applicant_entries(
                {"applicant": "Nombre del Solicitante de la Patente Instituto de Capacitación ICIPC"},
                "cvlac",
            )[0],
            {"name": "Instituto de Capacitación ICIPC", "source": "minciencias",
             "provenance": "cvlac"},
        )

    def test_institution_is_kept_only_when_it_is_not_an_office(self):
        self.assertIsNone(institution_name({"affiliation": "Superintendencia De Industria Y Comercio - S.I.C"}))
        self.assertEqual(
            institution_name({"affiliation": "UNIVERSIDAD INDUSTRIAL DE SANTANDER"}),
            "UNIVERSIDAD INDUSTRIAL DE SANTANDER",
        )

    def test_filing_date_and_jurisdiction(self):
        self.assertEqual(filing_date("2014-10-21"), (1413867600, 2014))
        self.assertEqual(filing_date("2014"), (None, None))
        self.assertEqual(jurisdiction_code("Estados Unidos"), "US")
        self.assertIsNone(jurisdiction_code("No Aplica"))


class PatentContractTest(unittest.TestCase):
    RECORD = {
        "product_type": "Patente de invención",
        "title": "Trampa para captura y monitoreo de Aedes aegypti",
        "registration_number": "13-095397-00000-0000",
        "presentation_date": "2014-10-21",
        "applicant": "Universidad Industrial de Santander",
        "affiliation": "UNIVERSIDAD INDUSTRIAL DE SANTANDER",
        "country": "Colombia",
        "profile_id": "0000075183",
        "profile_author_name": "Jonny Edward Duque Luna",
    }

    def normalize(self, record, source_id="0000075183"):
        return normalize_occurrence(
            route_cvlac("patents", record), record, source_kind="cvlac",
            source_id=source_id, source_collection="cv", source_url="",
            record_index=0, normalized_at=1,
        )

    def test_cvlac_patent_publishes_contract_fields(self):
        document = self.normalize(self.RECORD)
        self.assertEqual(
            document["applicants"],
            [{"name": "Universidad Industrial de Santander", "source": "minciencias",
              "provenance": "cvlac"}],
        )
        self.assertEqual((document["date_filed"], document["year_filed"]), (1413867600, 2014))
        self.assertEqual(document["jurisdiction"], "CO")
        self.assertIn(
            {"provenance": "minciencias", "source": "registration_number",
             "id": "13-095397-00000-0000"},
            document["external_ids"],
        )
        owner = [author for author in document["authors"] if author["id"] == "0000075183"]
        self.assertEqual(owner[0]["affiliations"], [{"name": "UNIVERSIDAD INDUSTRIAL DE SANTANDER"}])
        self.assertTrue(set(empty_kahi_patent()) <= set(document))

    def test_gruplac_year_is_not_a_filing_date(self):
        record = {
            "source_section": "Patentes", "product_type": "Patente de invención",
            "title": "Yeso paria", "registration_number": "No 2573",
            "holder": "INDUSTRIA YESERA SANTANDEREANA LTDA", "country": "Colombia",
            "year": 2017,
        }
        document = normalize_occurrence(
            route_gruplac(record), record, source_kind="gruplac", source_id="COL1",
            source_collection="gr", source_url="", record_index=0,
            group={"group_code": "COL1", "group_name": "Grupo"}, normalized_at=1,
        )
        if document is None:
            self.skipTest("the router does not take this GrupLAC section")
        self.assertIsNone(document["date_filed"])
        self.assertIsNone(document["year_filed"])
        self.assertEqual(document["applicants"][0]["provenance"], "gruplac")

    def test_merge_keeps_earliest_filing_and_all_applicants(self):
        first = self.normalize(self.RECORD)
        second_record = dict(self.RECORD, presentation_date="2013-04-12",
                             applicant="Ecopetrol S.A")
        second = self.normalize(second_record)
        second["_id"] = first["_id"]
        merged = merge_entity_documents(first, second)
        self.assertEqual(merged["year_filed"], 2013)
        self.assertEqual(
            [entry["name"] for entry in merged["applicants"]],
            ["Universidad Industrial de Santander", "Ecopetrol S.A"],
        )

    def test_backfill_from_occurrences_matches_the_contract(self):
        document = self.normalize(self.RECORD)
        backfill = fields_from_occurrences({
            "authors": document["authors"],
            "source_metadata": {"occurrences": [{
                "source_kind": "cvlac", "source_id": "0000075183",
                "metadata": self.RECORD,
            }]},
        })
        for field in ("applicants", "date_filed", "year_filed", "jurisdiction"):
            self.assertEqual(backfill[field], document[field], field)
        self.assertEqual(
            backfill["institutions"],
            [{"owner": "0000075183", "name": "UNIVERSIDAD INDUSTRIAL DE SANTANDER"}],
        )


class SlashSeparatorTest(unittest.TestCase):
    def test_slash_separates_organizations(self):
        self.assertEqual(
            parties("Universidad de Antioquia / Universidad del Cauca"),
            [("Universidad de Antioquia", ""), ("Universidad del Cauca", "")],
        )


if __name__ == "__main__":
    unittest.main()
