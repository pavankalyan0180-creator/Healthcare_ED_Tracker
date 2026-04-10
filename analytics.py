from datetime import datetime, timedelta
from sqlalchemy import func
from collections import defaultdict

def calculate_patient_analytics(db, Patient, time_range_days=30, zone_filter=None):
    """
    Calculate comprehensive patient analytics
    """
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=time_range_days)
    
    # Base query for the selected time range
    base_query = db.session.query(Patient).filter(
        Patient.admission_date >= start_date,
        Patient.admission_date <= end_date
    )
    
    if zone_filter and zone_filter != 'all':
        base_query = base_query.filter(Patient.zone == zone_filter)

    # Calculate key metrics
    total_patients = base_query.count()
    
    # Average length of stay (for discharged patients)
    discharged_patients = base_query.filter(
        Patient.discharge_date.isnot(None)
    ).all()
    
    total_stay_hours = 0
    stay_distribution = []
    
    for patient in discharged_patients:
        stay_duration = patient.discharge_date - patient.admission_date
        stay_hours = stay_duration.total_seconds() / 3600
        total_stay_hours += stay_hours
        stay_distribution.append(stay_hours)
    
    avg_length_of_stay = round(total_stay_hours / len(discharged_patients), 2) if discharged_patients else 0
    
    # Zone-wise analytics
    zones = ['red', 'orange', 'blue', 'green']
    zone_analytics = []
    zone_data = {
        'red': [], 'orange': [], 'blue': [], 'green': []
    }
    
    for zone in zones:
        zone_patients = base_query.filter(Patient.zone == zone).all()
        zone_total = len(zone_patients)
        
        # Calculate zone-specific metrics
        zone_stay_hours = sum(
            (p.discharge_date - p.admission_date).total_seconds() / 3600
            for p in zone_patients if p.discharge_date
        )
        
        zone_avg_stay = round(zone_stay_hours / zone_total, 2) if zone_total > 0 else 0
        
        # Calculate occupancy over time
        for day in range(time_range_days):
            date = start_date + timedelta(days=day)
            occupied = sum(1 for p in zone_patients if p.admission_date <= date and 
                         (p.discharge_date is None or p.discharge_date >= date))
            zone_data[zone].append(occupied)
        
        # Current occupancy
        current_occupied = sum(1 for p in zone_patients if not p.discharge_date)
        max_beds = {'red': 5, 'orange': 4, 'blue': 4, 'green': 4}[zone]
        current_occupancy = round((current_occupied / max_beds) * 100, 1)
        
        # Calculate turnover rate (patients per bed per day)
        turnover_rate = round(zone_total / (max_beds * time_range_days), 2)
        
        # Calculate peak hours
        admissions_by_hour = defaultdict(int)
        for patient in zone_patients:
            hour = patient.admission_date.hour
            admissions_by_hour[hour] += 1
        
        peak_hours = sorted(
            admissions_by_hour.items(),
            key=lambda x: x[1],
            reverse=True
        )[:2]
        
        peak_hours_str = f"{peak_hours[0][0]:02d}:00-{peak_hours[0][0]+1:02d}:00"
        
        zone_analytics.append({
            'name': zone.title(),
            'total_patients': zone_total,
            'avg_stay_duration': f"{zone_avg_stay:.1f} hours",
            'peak_hours': peak_hours_str,
            'current_occupancy': current_occupancy,
            'turnover_rate': turnover_rate
        })
    
    # Calculate treatment outcomes
    outcomes = {
        'Discharged': base_query.filter(Patient.outcome == 'discharged').count(),
        'Referred': base_query.filter(Patient.outcome == 'referred').count(),
        'LAMA': base_query.filter(Patient.outcome == 'lama').count(),
        'Deceased': base_query.filter(Patient.outcome == 'deceased').count()
    }
    
    # Generate time labels for charts
    zone_labels = [(start_date + timedelta(days=x)).strftime('%Y-%m-%d') 
                  for x in range(time_range_days)]
    
    # Prepare hourly admission data
    hour_labels = [f"{h:02d}:00" for h in range(24)]
    admissions_data = [0] * 24
    for patient in base_query.all():
        hour = patient.admission_date.hour
        admissions_data[hour] += 1
    
    return {
        'avg_length_of_stay': f"{avg_length_of_stay:.1f}",
        'total_patients_treated': total_patients,
        'current_occupancy_rate': round(
            sum(za['current_occupancy'] for za in zone_analytics) / len(zones),
            1
        ),
        'avg_treatment_time': f"{avg_length_of_stay:.1f}",
        'zone_analytics': zone_analytics,
        'zone_labels': zone_labels,
        'red_zone_data': zone_data['red'],
        'orange_zone_data': zone_data['orange'],
        'blue_zone_data': zone_data['blue'],
        'green_zone_data': zone_data['green'],
        'hour_labels': hour_labels,
        'admissions_data': admissions_data,
        'stay_distribution': stay_distribution,
        'outcome_labels': list(outcomes.keys()),
        'outcome_data': list(outcomes.values())
    }