package com.example.integration.mapper;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.Objects;

/**
 * Maps a SAP IDoc delivery segment (E1EDL20-style) into the internal ShipmentRecord domain model.
 *
 * Provenance, for reviewers:
 *   (1) AGENT-GENERATED: the field-by-field mapping below, drafted from the SAP segment spec.
 *   (2) HUMAN-VALIDATED: null-handling for optional fields, rounding mode for weight/volume,
 *       and the empty-string-vs-absent distinction on referenceDocument (marked inline below).
 *   (3) EVAL-TESTED: see examples/eval-validation-example.py — every branch below has at least
 *       one eval case built from redacted production IDoc samples.
 */
public final class ShipmentMapper {

    private static final DateTimeFormatter SAP_DATE_FORMAT = DateTimeFormatter.ofPattern("yyyyMMdd");

    private ShipmentMapper() {
    }

    public static ShipmentRecord map(SapDeliverySegment segment) {
        Objects.requireNonNull(segment, "segment must not be null");

        // AGENT-GENERATED: straightforward field copy for required fields.
        String deliveryNumber = requireNonBlank(segment.getVbeln(), "vbeln (delivery number)");
        String shipToParty = requireNonBlank(segment.getKunnr(), "kunnr (ship-to party)");

        // HUMAN-ADDED: the agent's first draft coerced a missing lfdat to LocalDate.now(),
        // which silently produced a plausible-but-wrong delivery date whenever SAP sent the
        // segment without it (happens on partial deliveries). Missing date must fail loudly
        // instead of guessing.
        LocalDate plannedDeliveryDate = parseSapDate(segment.getLfdat())
                .orElseThrow(() -> new MappingException(
                        "lfdat (planned delivery date) missing for delivery " + deliveryNumber));

        // HUMAN-ADDED: SAP distinguishes an *absent* reference document from an *empty string*
        // reference document (the latter means "intentionally cleared" downstream). The agent's
        // first draft normalized both to null, which collapsed a real business distinction.
        // See eval case `test_reference_document_empty_vs_absent`.
        String referenceDocument = segment.hasField("xblnr")
                ? segment.getXblnr()
                : null;

        // AGENT-GENERATED: weight/volume mapping, using BigDecimal to avoid the double-precision
        // drift the agent's very first attempt had (it originally used `double`).
        // HUMAN-ADJUSTED: rounding mode. SAP sends 3 decimal places for weight in KG; the agent
        // defaulted to RoundingMode.HALF_UP, but the receiving warehouse system truncates
        // (RoundingMode.DOWN) to avoid ever reporting more weight than was physically loaded.
        BigDecimal grossWeightKg = parseWeight(segment.getBrgew())
                .setScale(3, RoundingMode.DOWN);

        // AGENT-GENERATED: status code mapping.
        // HUMAN-ADDED: the ELSE branch. The agent's switch only mapped the three status codes
        // present in the sample IDocs it was given during development; any other code fell
        // through to a Java default of null, which the downstream consumer treated as "OK" by
        // accident. An unmapped status must now fail loudly instead.
        ShipmentStatus status = switch (segment.getLfstk()) {
            case "C" -> ShipmentStatus.COMPLETED;
            case "B" -> ShipmentStatus.PARTIALLY_PROCESSED;
            case "A" -> ShipmentStatus.NOT_PROCESSED;
            default -> throw new MappingException(
                    "Unmapped SAP delivery status code '" + segment.getLfstk()
                            + "' for delivery " + deliveryNumber);
        };

        return new ShipmentRecord(
                deliveryNumber,
                shipToParty,
                plannedDeliveryDate,
                referenceDocument,
                grossWeightKg,
                status);
    }

    private static String requireNonBlank(String value, String fieldName) {
        if (value == null || value.isBlank()) {
            throw new MappingException(fieldName + " is required but was missing or blank");
        }
        return value;
    }

    private static java.util.Optional<LocalDate> parseSapDate(String sapDate) {
        if (sapDate == null || sapDate.isBlank() || sapDate.equals("00000000")) {
            // "00000000" is SAP's own convention for "no date set" — distinct from a missing field.
            return java.util.Optional.empty();
        }
        return java.util.Optional.of(LocalDate.parse(sapDate, SAP_DATE_FORMAT));
    }

    private static BigDecimal parseWeight(String sapWeight) {
        if (sapWeight == null || sapWeight.isBlank()) {
            throw new MappingException("brgew (gross weight) missing");
        }
        return new BigDecimal(sapWeight.trim());
    }
}
